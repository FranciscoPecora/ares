"""Live access checks on every source. TLS verification is always on (Mozilla roots)."""

import json

import httpx

ES = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/"
EU = "https://api.tech.ec.europa.eu/search-api/prod/rest/search?apiKey=SEDIA&text=***&pageSize=1"
EDF = {
    "bool": {"must": [{"terms": {"type": ["1"]}}, {"terms": {"frameworkProgramme": ["44181033"]}}]}
}  # noqa: E501
CHECKS = {
    "TED daily package": ("GET", "https://ted.europa.eu/packages/daily/202600180", {}),
    "Spain, current feed": ("GET", ES + "licitacionesPerfilesContratanteCompleto3.atom", {}),
    "Spain, monthly ZIP": ("GET", ES + "licitacionesPerfilesContratanteCompleto3_202609.zip", {}),
    "Portugal, BASE API": ("GET", "https://www.base.gov.pt/APIBase2/GetInfoContrato", {}),
    "Portugal, dados.gov.pt": (
        "GET",
        "https://dados.gov.pt/api/1/datasets/contratos-publicos-portal-base-impic-contratos-de-2012-a-2026/",
        {},
    ),
    "EU portal, EDF topics": (
        "POST",
        EU,
        {
            "files": {
                "query": (None, json.dumps(EDF), "application/json"),
                "languages": (None, '["en"]', "application/json"),
            }
        },
    ),
}


def main() -> None:
    with httpx.Client(timeout=60, follow_redirects=True) as c:
        for name, (method, url, kw) in CHECKS.items():
            try:
                with c.stream(method, url, **kw) as r:
                    body = next(r.iter_bytes(120), b"")[:80]
                    print(f"{name:26} {r.status_code} {r.headers.get('content-type')} {body!r}")
            except httpx.HTTPError as e:
                print(f"{name:26} FAILED {e!r}")


if __name__ == "__main__":
    main()
