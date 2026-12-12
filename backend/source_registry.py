"""Initial official-source registry.

The scanner is not enabled by this file alone. Each source is explicitly
allowlisted; the next implementation step will fetch only its discovery URLs.
"""

OFFICIAL_SOURCES = [
    {
        "id": "teletalk_alljobs",
        "name": "Alljobs by Teletalk",
        "organizationKey": "teletalk_alljobs",
        "baseUrl": "https://alljobs.teletalk.com.bd/",
        "discoveryUrls": [
            "https://alljobs.teletalk.com.bd/",
            "https://alljobs.teletalk.com.bd/general-notices",
        ],
        "allowedDomains": ["alljobs.teletalk.com.bd", "teletalk.com.bd"],
        "sourceType": "government_job_portal",
        "enabled": True,
        "checkIntervalMinutes": 360,
    },
    {
        "id": "bpsc_main",
        "name": "Bangladesh Public Service Commission",
        "organizationKey": "bpsc",
        "baseUrl": "https://bpsc.gov.bd/",
        "discoveryUrls": [
            "https://bpsc.gov.bd/",
            "https://bpsc.gov.bd/pages/psc-exams/",
        ],
        "allowedDomains": ["bpsc.gov.bd"],
        "sourceType": "government_commission",
        "enabled": True,
        "checkIntervalMinutes": 360,
    },
]
