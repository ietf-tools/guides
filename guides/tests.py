# Copyright The IETF Trust 2019-2026, All Rights Reserved
import datetime
import importlib
import logging
import os
import re
import time

from unittest import mock

from pyquery import PyQuery

from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.core import mail
from django.contrib.auth.models import User
from django.utils import timezone

from .templatetags.guides_tags import stalecheck
from .utils import encode_email, decode_hash, EditLinkExpired
from . import ratelimit
from .models import Guide, Participant, Match, Language, LinkRequest, YEARS_MORETHANTEN, YNM_YES, YNM_NO, ATTEND_TWO, ATTEND_THREE, GEND_NOPREF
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


class LinkRequestLimitTests(TestCase):
    """The limits on mailing edit links; see guides/ratelimit.py"""

    def setUp(self):
        self.become = reverse('guides.views.become_guide')
        self.request = reverse('guides.views.request_guide')
        # Keep the limiter's log lines out of the test output. assertLogs still
        # sees them.
        handler = logging.NullHandler()
        logging.getLogger('guides.ratelimit').addHandler(handler)
        self.addCleanup(logging.getLogger('guides.ratelimit').removeHandler, handler)

    def _post(self, email, url=None, client='203.0.113.5', **extra):
        if client is not None:
            extra['HTTP_CF_CONNECTING_IP'] = client
        return self.client.post(url or self.become, dict(email=email), **extra)

    def _later(self, **delta):
        """Run the limiter as if this much time had passed"""
        return mock.patch('guides.ratelimit.timezone.now', return_value=timezone.now() + datetime.timedelta(**delta))

    def test_recipient_limit(self):
        for n in range(3):
            r = self._post('good@example.com')
            self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 3)
        sent_page = r.content

        # The fourth looks exactly like the first three, but sends nothing
        with self.assertLogs('guides.ratelimit', level='WARNING') as logs:
            r = self._post('good@example.com')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, sent_page)
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual([rec.levelname for rec in logs.records], ['WARNING'])
        self.assertEqual(logs.records[0].limit, 'recipient')
        self.assertNotIn('good@example.com', logs.output[0])

        # The two forms share the limit, and so do other clients
        r = self._post('good@example.com', url=self.request, client='198.51.100.7')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 3)

        # Other recipients are not affected
        self._post('other@example.com')
        self.assertEqual(len(mail.outbox), 4)
        self.assertEqual(mail.outbox[-1].to, ['other@example.com'])

        # An hour later the first recipient can be mailed again
        with self._later(minutes=61):
            self._post('good@example.com')
        self.assertEqual(len(mail.outbox), 5)
        self.assertEqual(mail.outbox[-1].to, ['good@example.com'])

    def test_recipient_limit_ignores_case_and_plus_tags(self):
        for email in ('good@example.com', 'Good@Example.COM', 'good+one@example.com'):
            self._post(email)
        self.assertEqual(len(mail.outbox), 3)
        # mail goes to the address as typed
        self.assertEqual(mail.outbox[-1].to, ['good+one@example.com'])
        self._post('good+two@example.com')
        self._post('GOOD+three@example.com')
        self.assertEqual(len(mail.outbox), 3)
        self._post('goodness@example.com')
        self.assertEqual(len(mail.outbox), 4)

    @override_settings(LINK_REQUESTS_PER_CLIENT_PER_HOUR=2)
    def test_client_limit(self):
        self._post('one@example.com')
        self._post('two@example.com')
        self.assertEqual(len(mail.outbox), 2)

        with self.assertLogs('guides.ratelimit', level='WARNING') as logs:
            r = self._post('three@example.com')
        self.assertEqual(r.status_code, 429)
        self.assertTemplateUsed(r, 'guides/too_many_requests.html')
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual([rec.levelname for rec in logs.records], ['WARNING'])
        self.assertEqual(logs.records[0].limit, 'client')

        # the other form is limited too
        r = self._post('three@example.com', url=self.request)
        self.assertEqual(r.status_code, 429)

        # a different client is not
        r = self._post('three@example.com', client='198.51.100.7')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 3)

        # and an hour later neither is the first one
        with self._later(minutes=61):
            r = self._post('four@example.com')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 4)

    @override_settings(LINK_REQUESTS_PER_CLIENT_PER_HOUR=1, EDIT_LINK_MAX_AGE_DAYS=9)
    def test_refusal_page_says_how_long_links_last(self):
        self._post('one@example.com')
        for url in (self.become, self.request):
            r = self._post('two@example.com', url=url)
            self.assertContains(r, 'Links work for 9 days after they are sent', status_code=429)

    @override_settings(LINK_REQUESTS_PER_CLIENT_PER_HOUR=2)
    def test_client_limit_groups_ipv6_by_64(self):
        self._post('one@example.com', client='2001:db8:1:2::1')
        self._post('two@example.com', client='2001:db8:1:2:aaaa:bbbb:cccc:dddd')
        r = self._post('three@example.com', client='2001:db8:1:2::3')
        self.assertEqual(r.status_code, 429)
        r = self._post('three@example.com', client='2001:db8:1:3::3')
        self.assertEqual(r.status_code, 200)

    @override_settings(LINK_REQUESTS_PER_CLIENT_PER_HOUR=3, LINK_REQUESTS_PER_RECIPIENT_PER_HOUR=1)
    def test_client_limit_counts_suppressed_requests(self):
        # Otherwise a client could tell a suppressed request from a sent one by
        # how many more requests it is allowed.
        for n in range(3):
            r = self._post('good@example.com')
            self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        r = self._post('other@example.com')
        self.assertEqual(r.status_code, 429)

    @override_settings(LINK_REQUESTS_PER_DAY=2)
    def test_site_limit(self):
        self._post('one@example.com', client='203.0.113.1')
        self._post('two@example.com', client='203.0.113.2')
        self.assertEqual(len(mail.outbox), 2)

        with self.assertLogs('guides.ratelimit', level='WARNING') as logs:
            r = self._post('three@example.com', client='203.0.113.3')
            r2 = self._post('four@example.com', client='203.0.113.4', url=self.request)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r2.status_code, 429)
        self.assertTemplateUsed(r, 'guides/too_many_requests.html')
        self.assertEqual(len(mail.outbox), 2)
        # This is what raises the alert: ERROR, with a message that does not vary
        self.assertEqual([rec.levelname for rec in logs.records], ['ERROR', 'ERROR'])
        self.assertEqual(logs.records[0].getMessage(), logs.records[1].getMessage())
        self.assertEqual(logs.records[0].limit, 'site')
        self.assertEqual(logs.records[0].limit_value, 2)

        with self._later(hours=23):
            r = self._post('three@example.com', client='203.0.113.3')
        self.assertEqual(r.status_code, 429)
        with self._later(hours=25):
            r = self._post('three@example.com', client='203.0.113.3')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 3)

    @override_settings(LINK_REQUESTS_PER_DAY=2, LINK_REQUESTS_PER_RECIPIENT_PER_HOUR=1)
    def test_site_limit_counts_mail_not_suppressed_requests(self):
        self._post('one@example.com', client='203.0.113.1')
        self._post('one@example.com', client='203.0.113.2')  # suppressed
        self.assertEqual(len(mail.outbox), 1)
        # the suppressed request sent nothing, so a second mail is still allowed
        r = self._post('two@example.com', client='203.0.113.3')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)
        r = self._post('three@example.com', client='203.0.113.4')
        self.assertEqual(r.status_code, 429)
        self.assertEqual(len(mail.outbox), 2)

    def test_stores_no_addresses_and_prunes(self):
        old = LinkRequest.objects.create(
            time=timezone.now() - datetime.timedelta(days=1, minutes=1),
            recipient_key='x', client_key='y', sent=True,
        )
        recent = LinkRequest.objects.create(
            time=timezone.now() - datetime.timedelta(hours=23),
            recipient_key='x', client_key='y', sent=True,
        )
        self._post('good@example.com')
        self.assertFalse(LinkRequest.objects.filter(pk=old.pk).exists())
        self.assertTrue(LinkRequest.objects.filter(pk=recent.pk).exists())
        row = LinkRequest.objects.exclude(pk=recent.pk).get()
        self.assertTrue(row.sent)
        for value in (row.recipient_key, row.client_key):
            self.assertRegex(value, r'^[0-9a-f]{64}$')
        # the keys depend on SECRET_KEY, so they cannot be recomputed without it
        with override_settings(SECRET_KEY='some-other-secret-key'):
            self.assertNotEqual(ratelimit._key('recipient', 'good@example.com'), row.recipient_key)
        self.assertEqual(ratelimit._key('recipient', 'good@example.com'), row.recipient_key)

    def test_invalid_form_is_not_counted(self):
        self._post('bad@address')
        self.assertEqual(LinkRequest.objects.count(), 0)

    def test_client_identification(self):
        rf = RequestFactory()
        def client(**meta):
            request = rf.post(self.become)
            request.META.pop('REMOTE_ADDR', None)
            request.META.update(meta)
            return ratelimit._client(request)
        # Cloudflare's header wins
        self.assertEqual(client(HTTP_CF_CONNECTING_IP='203.0.113.5', HTTP_X_FORWARDED_FOR='10.0.0.1, 10.0.0.2', REMOTE_ADDR='127.0.0.1'), '203.0.113.5')
        self.assertEqual(client(HTTP_CF_CONNECTING_IP='2001:db8:1:2:3:4:5:6'), '2001:db8:1:2::/64')
        self.assertEqual(client(HTTP_CF_CONNECTING_IP='::ffff:203.0.113.5'), '203.0.113.5')
        # Without it, or with one that is not an address, the peer: a real
        # client under runserver
        self.assertEqual(client(REMOTE_ADDR='127.0.0.1'), '127.0.0.1')
        self.assertEqual(client(HTTP_CF_CONNECTING_IP='not an address', REMOTE_ADDR='127.0.0.1'), '127.0.0.1')
        self.assertEqual(client(REMOTE_ADDR='2001:db8:1:2:3:4:5:6'), '2001:db8:1:2::/64')
        # Behind nginx there is no peer address, and X-Forwarded-For is not
        # used: its last entry would be the same for every client anyway. So
        # everyone shares one count.
        self.assertEqual(client(HTTP_X_FORWARDED_FOR='198.51.100.1, 10.0.0.2', REMOTE_ADDR=''), 'unknown')
        self.assertEqual(client(HTTP_CF_CONNECTING_IP='', REMOTE_ADDR=''), 'unknown')
        self.assertEqual(client(), 'unknown')

    @override_settings(LINK_REQUESTS_PER_CLIENT_PER_HOUR=2)
    def test_without_cf_connecting_ip_all_clients_share_one_count(self):
        # As it is behind nginx: no peer address, a different X-Forwarded-For
        # on each request
        behind_nginx = dict(client=None, REMOTE_ADDR='')
        self._post('one@example.com', HTTP_X_FORWARDED_FOR='198.51.100.1, 10.0.0.2', **behind_nginx)
        self._post('two@example.com', HTTP_X_FORWARDED_FOR='198.51.100.2, 10.0.0.3', **behind_nginx)
        self.assertEqual(len(mail.outbox), 2)
        r = self._post('three@example.com', HTTP_X_FORWARDED_FOR='198.51.100.3, 10.0.0.4', **behind_nginx)
        self.assertEqual(r.status_code, 429)
        # a request that does have the header is counted on its own
        r = self._post('three@example.com')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 3)

    def test_missing_cf_connecting_ip_is_an_error_where_it_is_expected(self):
        message = 'Link request arrived without a usable CF-Connecting-IP header'
        # Where the header is not expected (the default), nothing is logged
        with self.assertNoLogs('guides.ratelimit', level='WARNING'):
            self._post('one@example.com', client=None)
        with self.settings(LINK_REQUESTS_EXPECT_CF_CONNECTING_IP=True):
            # Where it is expected, a request that has it is not logged either
            with self.assertNoLogs('guides.ratelimit', level='WARNING'):
                self._post('two@example.com')
            # One without it, or with one that is not an address, is logged
            # once: at ERROR, which raises the alert, with a message that does
            # not vary
            for client in (None, 'not an address'):
                with self.assertLogs('guides.ratelimit', level='WARNING') as logs:
                    r = self._post('three@example.com', client=client)
                self.assertEqual([(rec.levelname, rec.getMessage()) for rec in logs.records], [('ERROR', message)])
                # and the request is still served
                self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 4)


class ProdSettingsTests(SimpleTestCase):
    """How production settings take their optional values from the environment"""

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

    LINK_LIMITS = dict(
        LINK_REQUESTS_PER_RECIPIENT_PER_HOUR=3,
        LINK_REQUESTS_PER_CLIENT_PER_HOUR=20,
        LINK_REQUESTS_PER_DAY=50,
    )

    def test_link_limit_defaults(self):
        prod = self._load_prod()
        for name, default in self.LINK_LIMITS.items():
            self.assertEqual(getattr(prod, name), default, name)

    def test_environment_overrides_link_limits(self):
        for name in self.LINK_LIMITS:
            prod = self._load_prod(**{'GUIDES_' + name: '7'})
            for other, default in self.LINK_LIMITS.items():
                self.assertEqual(getattr(prod, other), 7 if other == name else default, other)

    def test_bad_link_limits_are_refused(self):
        for name in self.LINK_LIMITS:
            for bad in ('0', '-3'):
                with self.assertRaises(RuntimeError):
                    self._load_prod(**{'GUIDES_' + name: bad})
            with self.assertRaises(ValueError):
                self._load_prod(**{'GUIDES_' + name: 'a few'})

    def test_cf_connecting_ip_is_expected_only_in_production(self):
        self.assertIs(self._load_prod().LINK_REQUESTS_EXPECT_CF_CONNECTING_IP, True)
        base = importlib.import_module('ietf_guides.settings.base')
        self.assertIs(base.LINK_REQUESTS_EXPECT_CF_CONNECTING_IP, False)

    def test_guides_log_lines_are_written_once(self):
        # gunicorn.conf.py gives the root logger a handler too. Alerts count
        # ERROR lines from this logger, so each must be written exactly once.
        guides_logger = self._load_prod().LOGGING['loggers']['guides']
        self.assertEqual(guides_logger['handlers'], ['console'])
        self.assertIs(guides_logger['propagate'], False)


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
