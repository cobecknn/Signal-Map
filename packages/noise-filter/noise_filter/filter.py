FILTER_VERSION = "v2"

EMAIL_LABELS = ["mail", "email"]
MARKETING_HOST_PREFIXES = ["mg.updates."]
MARKETING_COMMON_NAME_DOMAINS = ["exacttarget.com"]
CDN_HOSTNAMES = ["cdn.shopify.com", "cdn2.shopify.com"]
CDN_COMMON_NAME_DOMAINS = ["fastly.net", "cdngc.net"]
THIRD_PARTY_SAAS_COMMON_NAME_DOMAINS = ["statuspage.io"]


def filter_observation(raw_observation):
    if "obsId" not in raw_observation:
        raise ValueError("raw_observation is missing required field 'obsId'")

    payload = raw_observation.get("payload", {})
    if not isinstance(payload, dict):
        payload = {}

    hostname = _clean_hostname(payload.get("hostname", ""))
    labels = hostname.lstrip("*.").split(".")
    common_names = _certificate_common_names(payload)
    display_hostname = hostname
    if not display_hostname:
        display_hostname = "unknown hostname"
    filter_reasons = []

    if payload.get("wildcard") is True:
        filter_reasons.append(f"wildcard certificate: {display_hostname}")

    has_email_label = False
    for label in labels:
        if label in EMAIL_LABELS:
            has_email_label = True

    if has_email_label:
        filter_reasons.append(f"email infrastructure: {display_hostname}")

    for prefix in MARKETING_HOST_PREFIXES:
        if hostname.startswith(prefix):
            filter_reasons.append(f"marketing infrastructure: {display_hostname}")
            break

    for domain in MARKETING_COMMON_NAME_DOMAINS:
        if _common_name_matches(common_names, domain):
            filter_reasons.append(f"marketing vendor certificate: {domain}")
            break

    for domain in CDN_HOSTNAMES:
        if hostname == domain:
            filter_reasons.append(f"known CDN/vendor hostname: {domain}")
            break

    for domain in CDN_COMMON_NAME_DOMAINS:
        if _common_name_matches(common_names, domain):
            filter_reasons.append(f"known CDN/vendor certificate: {domain}")
            break

    for domain in THIRD_PARTY_SAAS_COMMON_NAME_DOMAINS:
        if _common_name_matches(common_names, domain):
            filter_reasons.append(f"third-party SaaS certificate: {domain}")
            break

    return {
        "obsId": raw_observation["obsId"],
        "kept": len(filter_reasons) == 0,
        "filterReasons": filter_reasons,
        "filterVersion": FILTER_VERSION,
    }


def _clean_hostname(value):
    if not isinstance(value, str):
        return ""
    return value.strip().lower().rstrip(".")


def _certificate_common_names(payload):
    certificates = payload.get("certificates", [])
    if not isinstance(certificates, list):
        return []

    common_names = []
    for certificate in certificates:
        if isinstance(certificate, dict):
            common_name = _clean_hostname(certificate.get("commonName", ""))
            if common_name:
                common_names.append(common_name)
    return common_names


def _common_name_matches(common_names, domain):
    for common_name in common_names:
        if common_name == domain or common_name.endswith("." + domain):
            return True
    return False
