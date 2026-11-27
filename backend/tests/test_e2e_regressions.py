"""End-to-end regressions for representative resume types.

These assert validation and response integrity rather than a predetermined career:
the fixture catalog is intentionally small and recommendations must remain retrieval-driven.
"""
from __future__ import annotations

import pytest


RESUMES = {
    "nursing": """# PROFILE\nRegistered nurse with 4 years of acute-care experience.\n## EXPERIENCE\nStaff Nurse, City Hospital, 2021 - 2025\n- Monitored vital signs, administered medications, documented care and educated patients.\n## EDUCATION\nBachelor of Science in Nursing, 2021\n## SKILLS\n- Basic Life Support (BLS)\n- Clinical documentation\n""",
    "engineering": """PROFILE\nMechanical engineer with 3 years of product-design experience.\nEXPERIENCE\nDesign Engineer, Forge Works, 2022 - 2025\n- Designed assemblies, reviewed drawings and tested prototypes with manufacturing teams.\nEDUCATION\nBachelor of Engineering, 2022\nSKILLS\nCAD, engineering drawings, testing\n""",
    "culinary": """PROFILE\nCulinary professional with restaurant kitchen experience.\nEXPERIENCE\nLine Cook, Market Kitchen, 2022 - 2025\n- Prepared dishes, followed food-safety procedures and coordinated service during busy shifts.\nEDUCATION\nCulinary diploma, 2021\nSKILLS\nFood preparation, menu execution, sanitation\n""",
    "data_science": """PROFILE\nData analyst with 2 years of analytics project experience.\nEXPERIENCE\nData Analyst, Insight Lab, 2023 - 2025\n- Built Python data pipelines, analysed experiments and presented dashboard findings.\nEDUCATION\nBachelor of Science in Statistics, 2023\nSKILLS\nPython, SQL, data analysis\n""",
    "fresher": """CAREER OBJECTIVE\nCivil engineering graduate seeking an entry-level role.\nEDUCATION\nB.E. Civil Engineering, 2026\nPROJECTS\n- Designed a small residential structure and estimated quantities.\n- Surveyed a road alignment for a university project.\nSKILLS\nAutoCAD, quantity estimation, surveying\n""",
}


@pytest.mark.parametrize("kind,text", RESUMES.items())
def test_representative_resume_e2e(client, kind, text):
    session = client.post("/api/resume/text", json={"text": text})
    assert session.status_code == 200, kind
    body = session.json()
    assert body["validation"]["decision"] in {"ACCEPT", "REVIEW"}
    response = client.post("/api/analyze", json={"session_id": body["session_id"], "text": text, "confirm_review": True})
    assert response.status_code == 200, response.text
    analysis = response.json()
    assert len(analysis["careers"]) == 3 and len(analysis["comparison"]) == 3
    assert all(c["requirements"]["evidenced"] <= c["requirements"]["listed"] for c in analysis["careers"])


@pytest.mark.parametrize("text", ["hello", "Invoice number 19\nAmount due $500\nThank you"])
def test_invalid_text_e2e_is_not_analysed(client, text):
    response = client.post("/api/resume/text", json={"text": text})
    assert response.status_code == 200
    assert response.json()["validation"]["decision"] == "REJECT"
