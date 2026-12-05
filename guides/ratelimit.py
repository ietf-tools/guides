# Copyright The IETF Trust 2026, All Rights Reserved
"""Limits on how many edit links the site will mail.

become_guide and request_guide mail a link to whatever address is typed into
them. Three limits keep that from being used to flood one inbox, to send from
one place to many addresses, or to send in bulk from many places:

  per recipient  settings.LINK_REQUESTS_PER_RECIPIENT_PER_HOUR
  per client     settings.LINK_REQUESTS_PER_CLIENT_PER_HOUR
  site-wide      settings.LINK_REQUESTS_PER_DAY

Cloudflare challenges and rate-limits these forms too. These limits are here so
that the site does not depend on that configuration staying as it is.
"""
import datetime
import ipaddress
import logging

from django.conf import settings
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import LinkRequest

logger = logging.getLogger(__name__)

HOUR = datetime.timedelta(hours=1)
DAY = datetime.timedelta(days=1)

# What check() tells the view to do.
SEND = 'send'          # mail the link
SUPPRESS = 'suppress'  # answer exactly as if the link was mailed, but send nothing
REFUSE = 'refuse'      # answer 429


def _key(kind, value):
    """A keyed hash, so that the table holds nothing that can be read back."""
    return salted_hmac('guides.ratelimit.' + kind, value, algorithm='sha256').hexdigest()


def _recipient(email):
    """The mailbox an address most likely delivers to.

    Case is ignored and a +tag is dropped, so that a+1@example.org and
    a+2@example.org cannot be used to get past the limit for a@example.org.
    This is only used to count; the mail goes to the address as typed.
    """
    local, _, domain = email.strip().lower().rpartition('@')
    return local.split('+', 1)[0] + '@' + domain


def _client(request):
    """The network the request came from.

    Cloudflare supplies the real client address in CF-Connecting-IP. If that
    header is absent the request did not come through Cloudflare, and the
    nearest peer is used instead: the last entry nginx put in X-Forwarded-For,
    or REMOTE_ADDR when there is no nginx. In that case many clients may share
    one count, which errs on the side of limiting.

    If the origin can be reached without going through Cloudflare, a client can
    set CF-Connecting-IP itself and so avoid this one limit. The other two do
    not depend on anything the client sends.
    """
    forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR', '')
    for candidate in (
        request.META.get('HTTP_CF_CONNECTING_IP', ''),
        forwarded_for.rsplit(',', 1)[-1],
        request.META.get('REMOTE_ADDR', ''),
    ):
        try:
            address = ipaddress.ip_address(candidate.strip())
        except ValueError:
            continue
        if address.version == 6 and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        if address.version == 6:
            # One customer normally holds a whole /64.
            return str(ipaddress.ip_network((address, 64), strict=False))
        return str(address)
    return 'unknown'


def check(request, email):
    """Decide what to do with a request to mail an edit link to email.

    Returns SEND, SUPPRESS or REFUSE, and records the request unless it is
    refused. Counting and recording are not one atomic step, so simultaneous
    requests can exceed a limit by one or two. That is close enough.
    """
    now = timezone.now()
    LinkRequest.objects.filter(time__lt=now - DAY).delete()

    recipient_key = _key('recipient', _recipient(email))
    client_key = _key('client', _client(request))
    last_hour = LinkRequest.objects.filter(time__gte=now - HOUR)

    # The client limit comes first and counts suppressed requests as well, so
    # that a client cannot use the difference between a 429 and a normal answer
    # to learn whether an address has recently asked for a link.
    limit = settings.LINK_REQUESTS_PER_CLIENT_PER_HOUR
    if last_hour.filter(client_key=client_key).count() >= limit:
        logger.warning(
            'Link request refused: hourly limit for one client reached',
            extra=dict(limit='client', limit_value=limit),
        )
        return REFUSE

    limit = settings.LINK_REQUESTS_PER_DAY
    if LinkRequest.objects.filter(time__gte=now - DAY, sent=True).count() >= limit:
        # ERROR on purpose: this is the level that raises an alert. The message
        # is constant because alerts are grouped by message; anything that
        # varies goes in the extra fields.
        logger.error(
            'Link request refused: daily site-wide limit reached',
            extra=dict(limit='site', limit_value=limit),
        )
        return REFUSE

    limit = settings.LINK_REQUESTS_PER_RECIPIENT_PER_HOUR
    send = last_hour.filter(recipient_key=recipient_key, sent=True).count() < limit
    LinkRequest.objects.create(
        time=now, recipient_key=recipient_key, client_key=client_key, sent=send,
    )
    if not send:
        logger.warning(
            'Link request suppressed: hourly limit for one recipient reached',
            # Enough of the key to see whether repeated lines concern the same
            # recipient, without recording the address.
            extra=dict(limit='recipient', limit_value=limit, recipient=recipient_key[:12]),
        )
        return SUPPRESS
    return SEND
