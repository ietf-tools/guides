# Copyright The IETF Trust 2019-2026, All Rights Reserved
from django.shortcuts import render, redirect, get_object_or_404
from django.core.mail import send_mail
from django.conf import settings
from django.urls import reverse
from django.http import Http404
from django.template.loader import render_to_string
from django.contrib.auth.decorators import login_required

from .models import Guide, Participant, Match, YNM_YES
from .utils import encode_email, decode_hash, EditLinkExpired
from . import ratelimit
from .forms import EmailForm, GuideForm, ParticipantForm, MatchForm, MatchEmailForm


def index(request):
    if request.user.is_authenticated:
        return redirect('guides.views.matcher_index')
    else:
        return render(request, 'guides/index.html', {})

@login_required
def matcher_index(request):
    stats = dict()
    stats['participants'] = Participant.objects.count()
    stats['guides'] = Guide.objects.count()
    stats['matches'] = Match.objects.count()
    stats['unmatched'] = Participant.objects.exclude(match__isnull=False, attending=YNM_YES).count()
    stats['guides_unused'] = Guide.objects.exclude(match__isnull=False).count()
    stats['guides_matched_but_willing'] = \
        Guide.objects.filter(match__isnull=False, multiple_guided=YNM_YES).count()
    return render(request, 'guides/matcher_index.html',dict(stats=stats))

def become_guide(request):
    if request.method == 'POST':
        form = EmailForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            verdict = ratelimit.check(request, email)
            if verdict == ratelimit.REFUSE:
                return render(request, 'guides/too_many_requests.html', dict(max_age_days=settings.EDIT_LINK_MAX_AGE_DAYS), status=429)
            if verdict == ratelimit.SEND:
                hash = encode_email(email,'guide')
                url = request.build_absolute_uri(reverse('guides.views.edit_info',kwargs=dict(hash=hash)))
                message = render_to_string('guides/guide_nextsteps.txt', dict(url=url, max_age_days=settings.EDIT_LINK_MAX_AGE_DAYS))
                send_mail(subject='Guide volunteer next steps', message=message, from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[email,])
            # Also the answer when ratelimit says SUPPRESS: see guides/ratelimit.py
            return render(request, 'guides/thanks_becoming.html',dict(email=email))
    else:
        form = EmailForm()
    context = dict(form=form,)
    return render(request, 'guides/become_a_guide.html', context)


def request_guide(request):
    if request.method == 'POST':
        form = EmailForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            verdict = ratelimit.check(request, email)
            if verdict == ratelimit.REFUSE:
                return render(request, 'guides/too_many_requests.html', dict(max_age_days=settings.EDIT_LINK_MAX_AGE_DAYS), status=429)
            if verdict == ratelimit.SEND:
                hash = encode_email(email,'participant')
                url = request.build_absolute_uri(reverse('guides.views.edit_info',kwargs=dict(hash=hash)))
                message = render_to_string('guides/participant_nextsteps.txt', dict(url=url, max_age_days=settings.EDIT_LINK_MAX_AGE_DAYS))
                send_mail(subject='IETF Guide Program next steps', message=message, from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[email,])
            # Also the answer when ratelimit says SUPPRESS: see guides/ratelimit.py
            return render(request, 'guides/thanks_becoming.html',dict(email=email))
    else:
        form = EmailForm()
    context = dict(form=form,)
    return render(request, 'guides/request_a_guide.html', context)


def edit_info(request, hash):
    try:
        decode = decode_hash(hash)
    except EditLinkExpired:
        # A link this site really did issue, but too long ago. Say so, and point
        # at the forms that mail a fresh one, rather than a bare 404.
        return render(request, 'guides/link_expired.html', dict(max_age_days=settings.EDIT_LINK_MAX_AGE_DAYS), status=410)
    if not decode:
        raise Http404 
    (request_type, email) = decode
    form = None
    modelclass = Guide if request_type=='guide' else Participant
    formclass = GuideForm if request_type=='guide' else ParticipantForm
    instance = modelclass.objects.filter(email=email).first()

    # handle submissions
    if request.method == 'POST':
        # Bind to the existing record, if any, so that fields the form does not
        # carry (admin_notes) keep their values instead of being reset.
        form = formclass(request.POST, instance=instance)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.email = email
            obj.save()
            form.save_m2m()
            message='IETF {} {} {} <{}> has {} their information'.format(request_type, obj.given_name, obj.surname, obj.email, 'updated' if instance else 'created')
            send_mail(
                subject=message,
                message=message,
                from_email = settings.DEFAULT_FROM_EMAIL,
                recipient_list = [settings.DEFAULT_FROM_EMAIL],
            )
            return render(request,'guides/saved.html', dict(obj=obj))

    template = 'guides/edit_info_guide.html' if request_type=='guide' else 'guides/edit_info_participant.html'
    if not form:
        form = formclass(instance=instance) if instance else formclass()

    return render(request, template, dict(email=email, form=form))

@login_required
def make_match(request):
    if request.method == 'POST':
        form = MatchForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.by = request.user
            obj.save()
            return redirect(reverse('guides.views.send_match_email', kwargs=dict(match_id=obj.pk)))
    else:
       form = MatchForm()
    return render(request,'guides/makematch.html', dict(form=form))

@login_required
def send_match_email(request, match_id):
    match = get_object_or_404(Match, id=match_id)
    if request.method=='POST':
        if request.POST.get("send"):
            form = MatchEmailForm(request.POST, match=match)
            if form.is_valid():
               message = form.cleaned_data['message'] 
               send_mail(subject='IETF Guide Program Match', message=message, from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[match.participant.email, match.guide.email, match.by.email])
               return redirect(reverse('guides.views.matcher_index'))
        elif request.POST.get("cancel"):
            match.delete()
            return redirect(reverse('guides.views.matcher_index'))
        else:
            pass

    form = MatchEmailForm(match = match) 
    return render(request,'guides/send_match_email.html',dict(match=match, form=form))

