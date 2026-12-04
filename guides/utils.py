# Copyright The IETF Trust 2019-2026, All Rights Reserved
import datetime

from django.conf import settings
from django.core import signing

# Namespaces the signature so these tokens are useless anywhere else SECRET_KEY
# is used for signing (sessions, password resets, ...).
EDIT_LINK_SALT = 'guides.edit_info'

REQUEST_TYPES = ('guide', 'participant')


class EditLinkExpired(Exception):
    """The token was genuinely issued by this site, but too long ago."""


def encode_email(email, request_type):
    """Return a signed, timestamped token naming an email address and a request type.

    The token is the only access control on edit_info, so it must not be
    computable by anyone who lacks SECRET_KEY. It is an HMAC-signed value (see
    django.core.signing), not an encoding: knowing any number of other tokens
    does not help construct this one.
    """
    if request_type not in REQUEST_TYPES:
        raise ValueError('unknown request type: {!r}'.format(request_type))
    return signing.dumps({'t': request_type, 'e': email}, salt=EDIT_LINK_SALT)


def decode_hash(hash):
    """Return (request_type, email) for a valid token, or () for an invalid one.

    Raises EditLinkExpired when the signature is good but the token is older than
    settings.EDIT_LINK_MAX_AGE_DAYS.
    """
    max_age = datetime.timedelta(days=settings.EDIT_LINK_MAX_AGE_DAYS)
    try:
        data = signing.loads(hash, salt=EDIT_LINK_SALT, max_age=max_age)
    except signing.SignatureExpired:
        raise EditLinkExpired()
    except signing.BadSignature:
        return ()
    if not isinstance(data, dict):
        return ()
    request_type = data.get('t')
    email = data.get('e')
    if request_type not in REQUEST_TYPES or not isinstance(email, str) or not email:
        return ()
    return request_type, email
