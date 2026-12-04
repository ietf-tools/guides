# Copyright The IETF Trust 2019-2026, All Rights Reserved
import datetime
import importlib
import os
import re
import time

from unittest import mock

from pyquery import PyQuery

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.core import mail
from django.contrib.auth.models import User

from .templatetags.guides_tags import stalecheck
from .utils import encode_email, decode_hash, EditLinkExpired
from .models import Guide, Participant, Match, Language, YEARS_MORETHANTEN, YNM_YES, YNM_NO, ATTEND_TWO, ATTEND_THREE, GEND_NOPREF
from .factories import GuideFactory, ParticipantFactory, MatchFactory, LanguageFactory, AreaFactory

class GuidesTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username='testuser', password='password', email='tester@example.com')
        LanguageFactory.create_batch(10)
        AreaFactory.create_batch(8)

    def test_index(self):
        url = reverse('guides.views.index', kwargs=dict())
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)

        logged_in = self.client.login(username='testuser',password='password')
        self.assertTrue(logged_in)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 302)
        r = self.client.get(r.url)
        self.assertEqual(r.status_code, 200)


    def test_become_guide(self):
        url = reverse('guides.views.become_guide', kwargs=dict())
        r = self.client.get(url)
        self.assertEqual(r.status_code,200)
        r = self.client.post(url,dict(email='bad@address'))
        self.assertEqual(r.status_code,200)
        q = PyQuery(r.content)
        self.assertTrue(q('form>.has-error'))
        r = self.client.post(url,dict(email='good@example.com'))
        self.assertEqual(r.status_code,200)
        q = PyQuery(r.content)
        self.assertFalse(q('form>.has-error'))
        self.assertEqual(len(mail.outbox),1)
        self.assertEqual(mail.outbox[-1].to,['good@example.com'])
        hash = re.search(r'edit_info/([^>\s]+)', mail.outbox[-1].body).group(1)
        self.assertEqual(decode_hash(hash), ('guide', 'good@example.com'))
        self.assertIn('for the next 21 days', mail.outbox[-1].body)

    def test_request_guide(self):
        url = reverse('guides.views.request_guide', kwargs=dict())
        r = self.client.get(url)
        self.assertEqual(r.status_code,200)
        r = self.client.post(url,dict(email='bad@address'))
        self.assertEqual(r.status_code,200)
        q = PyQuery(r.content)
        self.assertTrue(q('form>.has-error'))
        r = self.client.post(url,dict(email='good@example.com'))
        self.assertEqual(r.status_code,200)
        q = PyQuery(r.content)
        self.assertFalse(q('form>.has-error'))
        self.assertEqual(len(mail.outbox),1)
        self.assertEqual(mail.outbox[-1].to,['good@example.com'])
        hash = re.search(r'edit_info/([^>\s]+)', mail.outbox[-1].body).group(1)
        self.assertEqual(decode_hash(hash), ('participant', 'good@example.com'))
        self.assertIn('for the next 21 days', mail.outbox[-1].body)

    def test_edit_info(self):
        url = reverse('guides.views.edit_info', kwargs=dict(hash='abIEBSDHeb235Heb3sii8EEsgarbage'))
        r = self.client.get(url)
        self.assertEqual(r.status_code,404)

        hash = encode_email('test@example.com','guide')
        url = reverse('guides.views.edit_info', kwargs=dict(hash=hash))
        r = self.client.get(url)
        self.assertEqual(r.status_code,200)
        r = self.client.post(url,
            dict(
                given_name="Random",
                surname="Guide",
                affiliation="LackOf",
                country="Old",
                language="1",
                ietf_years=YEARS_MORETHANTEN,
                multiple_guided=YNM_YES,
                give_intro=YNM_YES,
                areas=[2,5],
                groups='blarg, burgle, baz',
                remote=YNM_NO,
                help_frequency="ONE",
                accept_remote=YNM_YES,
                gender_pref=GEND_NOPREF,
                additional_info="Nope.",
            )
        )
        self.assertEqual(r.status_code,200)
        q = PyQuery(r.content)
        self.assertFalse(q('form>.has-error')) 
        self.assertEqual(Guide.objects.count(),1)

        hash = encode_email('test@example.com','participant')
        url = reverse('guides.views.edit_info', kwargs=dict(hash=hash))
        r = self.client.get(url)
        self.assertEqual(r.status_code,200)
        r = self.client.post(url,
            dict(
                attending=YNM_YES,
                given_name="Random",
                surname="Participant",
                affiliation="DoNotHave",
                country="Old",
                language="1",
                attend=ATTEND_TWO,
                topics="sandwiches",
                areas=[1,3],
                groups='anything+contining+"bis"',
                gender_pref=GEND_NOPREF,
                remote=YNM_YES,
                additional_info="peace",
            )
        )
        self.assertEqual(r.status_code,200)
        q = PyQuery(r.content)
        self.assertFalse(q('form>.has-error')) 
        self.assertEqual(Participant.objects.count(),1)

    GUIDE_POST = dict(
        given_name="Random",
        surname="Guide",
        affiliation="LackOf",
        country="Old",
        language="1",
        ietf_years=YEARS_MORETHANTEN,
        multiple_guided=YNM_YES,
        give_intro=YNM_YES,
        areas=[2,5],
        groups='blarg, burgle, baz',
        remote=YNM_NO,
        help_frequency="ONE",
        accept_remote=YNM_YES,
        gender_pref=GEND_NOPREF,
        additional_info="Nope.",
    )

    def _edit_url(self, hash):
        return reverse('guides.views.edit_info', kwargs=dict(hash=hash))

    def test_edit_info_rejects_forged_links(self):
        GuideFactory(email='victim@example.com')
        genuine = encode_email('victim@example.com', 'guide')
        other = encode_email('attacker@example.com', 'guide')
        payload, timestamp, signature = genuine.split(':')
        other_payload, other_timestamp, other_signature = other.split(':')

        forgeries = [
            # the victim's payload with a signature issued for a different address
            ':'.join([payload, other_timestamp, other_signature]),
            # a genuine token with one character of the signature changed
            genuine[:-1] + ('A' if genuine[-1] != 'A' else 'B'),
            # a genuine token re-typed from guide to participant
            ':'.join([encode_email('victim@example.com', 'participant').split(':')[0], timestamp, signature]),
            # the unsigned payload alone, and the pre-signing (Hashids) link format
            payload,
            'abIEBSDHeb235Heb3sii8EEs',
        ]
        for hash in forgeries:
            r = self.client.get(self._edit_url(hash))
            self.assertEqual(r.status_code, 404, hash)
            r = self.client.post(self._edit_url(hash), self.GUIDE_POST)
            self.assertEqual(r.status_code, 404, hash)
        self.assertNotEqual(Guide.objects.get(email='victim@example.com').surname, 'Guide')

        # A token signed with a different SECRET_KEY is not accepted either
        with override_settings(SECRET_KEY='some-other-secret-key'):
            foreign = encode_email('victim@example.com', 'guide')
        self.assertEqual(self.client.get(self._edit_url(foreign)).status_code, 404)

        # and the genuine one still is
        self.assertEqual(self.client.get(self._edit_url(genuine)).status_code, 200)

    def test_edit_info_link_expires(self):
        GuideFactory(email='test@example.com', surname='Before')
        url = self._edit_url(encode_email('test@example.com', 'guide'))
        day = 24 * 60 * 60
        now = time.time()

        with mock.patch('django.core.signing.time.time', return_value=now + 20 * day):
            self.assertEqual(self.client.get(url).status_code, 200)

        with mock.patch('django.core.signing.time.time', return_value=now + 22 * day):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 410)
            self.assertTemplateUsed(r, 'guides/link_expired.html')
            self.assertContains(r, reverse('guides.views.become_guide'), status_code=410)
            r = self.client.post(url, self.GUIDE_POST)
            self.assertEqual(r.status_code, 410)
        self.assertEqual(Guide.objects.get(email='test@example.com').surname, 'Before')

        # The lifetime follows the setting
        with override_settings(EDIT_LINK_MAX_AGE_DAYS=1):
            with mock.patch('django.core.signing.time.time', return_value=now + 2 * day):
                self.assertEqual(self.client.get(url).status_code, 410)
                with self.assertRaises(EditLinkExpired):
                    decode_hash(url.rsplit('/', 1)[1])

    def test_edit_info_update_keeps_admin_notes(self):
        GuideFactory(email='test@example.com', surname='Before', admin_notes='Keep this note')
        url = self._edit_url(encode_email('test@example.com', 'guide'))
        r = self.client.post(url, self.GUIDE_POST)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(PyQuery(r.content)('form>.has-error'))
        self.assertEqual(Guide.objects.count(), 1)
        guide = Guide.objects.get(email='test@example.com')
        self.assertEqual(guide.surname, 'Guide')
        self.assertEqual(guide.admin_notes, 'Keep this note')
        self.assertEqual(sorted(guide.areas.values_list('pk', flat=True)), [2, 5])
        self.assertIn('has updated their information', mail.outbox[-1].subject)

    def test_participant_non_latin_name(self):
        url = reverse('guides.views.request_guide', kwargs=dict())
        r = self.client.post(url, dict(email='zhangsan@example.com'))
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        self.assertFalse(q('form>.has-error'))

        hash = encode_email('zhangsan@example.com', 'participant')
        url = reverse('guides.views.edit_info', kwargs=dict(hash=hash))
        r = self.client.post(url,
            dict(
                attending=YNM_YES,
                given_name="张三",
                surname="张",
                affiliation="示例单位",
                country="China",
                language="1",
                attend=ATTEND_TWO,
                topics="routing protocols",
                areas=[1, 3],
                groups='rtgwg',
                gender_pref=GEND_NOPREF,
                remote=YNM_NO,
                additional_info="",
            )
        )
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        self.assertFalse(q('form>.has-error'))
        participant = Participant.objects.get(email='zhangsan@example.com')
        self.assertEqual(participant.given_name, '张三')

    def test_make_match(self):
        guide = GuideFactory()
        participant=ParticipantFactory()
        participant.attending = YNM_YES
        participant.save()
        url = reverse('guides.views.make_match')
        r = self.client.get(url)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.url.startswith(reverse('login')))
        self.client.login(username='testuser', password='password')
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)

        r = self.client.post(url,dict(participant=participant.pk, guide=guide.pk ))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Match.objects.exists())
        match = Match.objects.first()
        self.assertEqual(r.url, reverse('guides.views.send_match_email',kwargs=dict(match_id=match.pk)))

    def test_match_email(self):
        match = MatchFactory(by=self.user)
        url = reverse('guides.views.send_match_email', kwargs=dict(match_id=match.pk))
        r = self.client.get(url)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.url.startswith(reverse('login')))
        self.client.login(username='testuser', password='password')
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        r = self.client.post(url,dict(send="send", message="Override all the messages"))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox),1)
        self.assertEqual(mail.outbox[0].body,"Override all the messages")

    def test_cancel_match(self):
        match = MatchFactory(by=self.user)
        url = reverse('guides.views.send_match_email', kwargs=dict(match_id=match.pk))
        self.client.login(username='testuser', password='password')
        r = self.client.post(url,dict(cancel="cancel", message="Override all the messages"))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox),0)
        self.assertFalse(Match.objects.filter(pk=match.pk).exists())


class ProdSettingsTests(SimpleTestCase):
    """How production settings take the edit link lifetime from the environment"""

    REQUIRED_ENV = dict(
        SECRET_KEY='not-the-real-one',
        EMAIL_HOST='localhost',
        EMAIL_PORT='25',
        ADMINS='Admin <admin@example.org>',
        ALLOWED_HOSTS='guides.example.org',
        CSRF_TRUSTED_ORIGINS='https://guides.example.org',
        DB_NAME='guides', DB_HOST='db', DB_PORT='5432', DB_USER='guides', DB_PASS='x',
    )

    def _load_prod(self, **extra):
        env = dict(self.REQUIRED_ENV, **extra)
        # clear=True: nothing from the real environment leaks into the module
        with mock.patch.dict(os.environ, env, clear=True):
            # Importing the module only evaluates it; it does not change the
            # settings the tests are running under.
            module = importlib.import_module('ietf_guides.settings.prod')
            return importlib.reload(module)

    def test_default_is_three_weeks(self):
        self.assertEqual(self._load_prod().EDIT_LINK_MAX_AGE_DAYS, 21)

    def test_environment_overrides_default(self):
        self.assertEqual(self._load_prod(GUIDES_EDIT_LINK_MAX_AGE_DAYS='7').EDIT_LINK_MAX_AGE_DAYS, 7)

    def test_bad_values_are_refused(self):
        for bad in ('0', '-3'):
            with self.assertRaises(RuntimeError):
                self._load_prod(GUIDES_EDIT_LINK_MAX_AGE_DAYS=bad)
        with self.assertRaises(ValueError):
            self._load_prod(GUIDES_EDIT_LINK_MAX_AGE_DAYS='three weeks')


class StalecheckTagTests(TestCase):

    def _date(self, days_ago):
        return (datetime.datetime.now() - datetime.timedelta(days=days_ago)).strftime("%Y/%m/%d")

    def test_recent_slash_format(self):
        self.assertEqual(stalecheck(self._date(10)), "")

    def test_stale_slash_format(self):
        result = stalecheck(self._date(90))
        self.assertIn('stale', result)
        self.assertIn('alert-warning', result)

    def test_recent_dash_format(self):
        date = (datetime.datetime.now() - datetime.timedelta(days=10)).strftime("%Y-%m-%d")
        self.assertEqual(stalecheck(date), "")

    def test_stale_dash_format(self):
        date = (datetime.datetime.now() - datetime.timedelta(days=90)).strftime("%Y-%m-%d")
        result = stalecheck(date)
        self.assertIn('stale', result)
        self.assertIn('alert-warning', result)

    def test_unparsable(self):
        result = stalecheck("not-a-date")
        self.assertIn('unparsable', result)
        self.assertIn('alert-danger', result)
