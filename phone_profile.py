"""Build the exact qualified temporary local profile from the phone's own
original overlay and the unmodified Apple-hosted iPhone donor.
No profiles, subscriber information, or device-specific backups are shipped.
"""
from __future__ import annotations
import copy
import hashlib
import io
import plistlib
import re
import zipfile

SECTIONS = ("CarrierEntitlements", "RemoteCardProvisioningSettings")
IDENTITY = ("CarrierName", "HomeBundleIdentifier", "SupportedPLMNs")
BASE_SHA = "823e303a84b3ea00d28aad0df6b288da88cd16072ec697f4dac4d8c8912c4f09"
DONOR_SHA = "a1da6103c01d13fa444d670aedb50943d028fd783b70107a126ceedd8c2266f2"
V5_SHA = "2ca8d8a1d6f4b9f3c8b937e4475a926dc6638b65bccf3f8ff54304c8f4b168c1"
CANDIDATE_SHA = "ad3299591083e170e8a154d8e53e72588dfaf6e7ade68b694b699890a5eb30ac"
OVERLAY = "/var/mobile/Library/Carrier Bundles/Overlay/device+carrier+20815+D10+50.0.1.plist"

def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()



def verified(raw: bytes, expected: str) -> bytes:
    if not re.fullmatch(r'[0-9a-f]{64}', expected) or digest(raw) != expected:
        raise ValueError('Input SHA256 mismatch')
    return raw



def dictionary(raw: bytes) -> dict:
    obj = plistlib.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError('Expected a plist dictionary')
    return obj



def donor_profile(raw: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        root = 'Payload/Free_fr.bundle/'
        for name in ('Info.plist', 'carrier.plist'):
            if z.namelist().count(root + name) != 1:
                raise ValueError('Missing or ambiguous Free bundle file')
        info = dictionary(z.read(root + 'Info.plist'))
        if (info.get('CFBundleIdentifier'), info.get('CFBundleVersion')) != ('com.apple.Free_fr', '67.1'):
            raise ValueError('Unexpected donor identity/version')
        return dictionary(z.read(root + 'carrier.plist'))



def version(value: str) -> tuple[int, ...]:
    if not isinstance(value, str) or not re.fullmatch(r'\d+(?:\.\d+){0,3}', value):
        raise ValueError('Invalid OS version')
    parts = tuple(map(int, value.split('.')))
    return parts + (0,) * (4 - len(parts))



def assemble(base: dict, donor: dict) -> dict:
    """In-memory candidate using unchanged provider fields, never for installation."""
    if base.get('CarrierName') != 'Free' or donor.get('CarrierName') != 'Free':
        raise ValueError('Unexpected carrier')
    if any(k not in base or k not in donor or base[k] != donor[k] for k in IDENTITY):
        raise ValueError('Carrier identity mismatch')
    if any(k in base for k in SECTIONS):
        raise ValueError('Refusing to overwrite existing provisioning settings')
    for k in SECTIONS:
        if not isinstance(donor.get(k), dict) or not donor[k]:
            raise ValueError('Missing donor section: ' + k)
    settings = donor[SECTIONS[1]]
    version(settings.get('MinCompatibleWatchOS'))
    if not isinstance(settings.get('SupportedSKUs'), list) or not settings['SupportedSKUs']:
        raise ValueError('Missing donor device eligibility data')
    result = copy.deepcopy(base)
    for k in SECTIONS:
        result[k] = copy.deepcopy(donor[k])
    return result



def local_watchos_compatibility_probe(base_raw: bytes, donor_raw: bytes,
                                      base_sha: str, donor_sha: str) -> tuple[bytes, dict]:
    """Diagnostic for our real watchOS 10.6.2 on a subscribed Free line.

    Adapt just the local software compatibility declaration. Do not alter the
    reported device identity, SKU list, authentication, server URL, or any
    operator-side authorization. This is not a certified provisioning profile.
    """
    base = dictionary(verified(base_raw, base_sha))
    donor = donor_profile(verified(donor_raw, donor_sha))
    reference = assemble(base, donor)
    candidate = copy.deepcopy(reference)
    settings = candidate[SECTIONS[1]]
    old = settings['MinCompatibleWatchOS']
    if old != '26.2':
        raise ValueError('Unexpected original software compatibility declaration')
    settings['MinCompatibleWatchOS'] = '10.6.2'
    raw = plistlib.dumps(candidate, fmt=plistlib.FMT_BINARY)
    roundtrip = dictionary(raw)
    restored = copy.deepcopy(roundtrip)
    restored[SECTIONS[1]]['MinCompatibleWatchOS'] = old
    if restored != reference or roundtrip != candidate:
        raise ValueError('Probe must differ from reference by one local setting only')
    return raw, {
        'status': 'LOCAL_COMPATIBILITY_DIAGNOSTIC',
        'base_sha256': base_sha, 'donor_sha256': donor_sha,
        'reference_sha256': digest(plistlib.dumps(reference, fmt=plistlib.FMT_BINARY)),
        'candidate_sha256': digest(raw),
        'changed_local_setting': 'RemoteCardProvisioningSettings.MinCompatibleWatchOS',
        'original_minimum': old, 'experimental_local_minimum': '10.6.2',
        'identity_and_authentication_preserved': True,
        'sku_list_preserved': True,
        'operator_approval_verified': False, 'activation_verified': False,
        'limitations': 'Experimental local software compatibility only; Free authorization and profile acceptance must still succeed with the actual device. Not an official supported configuration.',
    }



def local_entitlement_transport_probe(base_raw: bytes, donor_raw: bytes,
                                      base_sha: str, donor_sha: str) -> tuple[bytes, dict]:
    """Test ordinary Internet routing for genuine carrier authorization.

    Extend the previous local compatibility diagnostic solely with the
    entitlement traffic transport bit documented in actual carrier profiles.
    No account status, authentication, server URL, IMS or emergency APN changes.
    """
    prior_raw, prior_report = local_watchos_compatibility_probe(
        base_raw, donor_raw, base_sha, donor_sha)
    prior = dictionary(prior_raw)
    donor = donor_profile(verified(donor_raw, donor_sha))
    transport_bit = 32768
    def internet_apn(profile):
        apns = profile.get('apns')
        if not isinstance(apns, list):
            raise ValueError('Missing APN list')
        matches = [(i, a) for i, a in enumerate(apns)
                   if isinstance(a, dict) and a.get('apn') == 'free'
                   and type(a.get('type-mask')) is int and a['type-mask'] & 1]
        if len(matches) != 1:
            raise ValueError('Expected exactly one Free internet APN')
        return matches[0]
    index, apn = internet_apn(prior)
    _, donor_apn = internet_apn(donor)
    key = 'AllowedServicesTypeMaskOnInternet'
    if apn['type-mask'] != 51 or donor_apn['type-mask'] != 32819:
        raise ValueError('Unexpected Free internet APN transport declaration')
    if key in prior or donor.get(key) != 32770:
        raise ValueError('Unexpected Internet service routing declaration')
    for k in ('AllowedProtocolMask', 'DefaultProtocolMask'):
        if apn.get(k) != donor_apn.get(k) or apn.get(k) != 3:
            raise ValueError('Unexpected IP transport mismatch')
    candidate = copy.deepcopy(prior)
    candidate['apns'][index]['type-mask'] |= transport_bit
    # The single bit is also present in stock iOS 15 carrier profiles.
    # Do not import unrelated service bits or modem settings.
    candidate[key] = transport_bit
    raw = plistlib.dumps(candidate, fmt=plistlib.FMT_BINARY)
    check = dictionary(raw)
    if check != candidate:
        raise ValueError('Probe serialization changed data')
    check['apns'][index]['type-mask'] = apn['type-mask']
    del check[key]
    if check != prior:
        raise ValueError('Non-transport setting changed')
    return raw, {
        'status': 'LOCAL_TRANSPORT_DIAGNOSTIC',
        'base_sha256': base_sha, 'donor_sha256': donor_sha,
        'reference_trial4_sha256': prior_report['candidate_sha256'],
        'candidate_sha256': digest(raw),
        'changes': ['Internet APN: add carrier entitlement traffic transport',
                    'Allow the same service on the Internet APN'],
        'other_trial4_fields_preserved': True,
        'operator_approval_verified': False,
        'activation_verified': False,
        'limitations': 'Transport compatibility hypothesis, not proof of server acceptance. Normal Free authorization remains mandatory.',
    }


def build_profile(base_raw: bytes, donor_raw: bytes) -> bytes:
    """Reproduce V5.1 byte for byte; fail closed on unqualified input."""
    prior, report = local_entitlement_transport_probe(
        base_raw, donor_raw, BASE_SHA, DONOR_SHA)
    verified(prior, V5_SHA)
    profile = dictionary(prior)
    if profile.get("AllowedServicesTypeMaskOnInternet") != 32768:
        raise ValueError("Unexpected V5 profile")
    profile["AllowedServicesTypeMaskOnInternet"] = 32770
    raw = plistlib.dumps(profile, fmt=plistlib.FMT_BINARY)
    verified(raw, CANDIDATE_SHA)
    return raw
