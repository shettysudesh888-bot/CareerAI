"""Write a SMALL TEST FIXTURE catalog in the O*NET 31.0 CSV layout.

THIS IS NOT O*NET DATA. Occupation codes and titles are real O*NET-SOC codes and titles, but every
description, task, software list, rating and element description below was written for CareerAI's
automated tests. The index built from it is labelled kind="test_fixture" and the UI shows a warning
banner whenever it is loaded. The real application uses the official files from download_onet.py.

    python backend/tests/fixtures/make_fixture_catalog.py <output_dir>
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ELEMENTS = {  # id: (name, description, kind)
    "FX.ES.01": ("Reading Comprehension", "Understanding written sentences and paragraphs in work-related documents.", "es"),
    "FX.ES.02": ("Writing", "Communicating effectively in writing as appropriate for the needs of the audience.", "es"),
    "FX.ES.03": ("Mathematics", "Using mathematics to solve problems.", "es"),
    "FX.ES.04": ("Critical Thinking", "Using logic and reasoning to identify the strengths and weaknesses of alternative solutions.", "es"),
    "FX.ES.05": ("Programming", "Writing computer programs for various purposes.", "es"),
    "FX.ES.06": ("Monitoring", "Monitoring or assessing the performance of yourself, other individuals, or organizations to make improvements.", "es"),
    "FX.ES.07": ("Instructing", "Teaching others how to do something.", "es"),
    "FX.ES.08": ("Service Orientation", "Actively looking for ways to help people.", "es"),
    "FX.ES.09": ("Systems Analysis", "Determining how a system should work and how changes will affect outcomes.", "es"),
    "FX.ES.10": ("Science", "Using scientific rules and methods to solve problems.", "es"),
    "FX.ES.11": ("Persuasion", "Persuading others to change their minds or behavior.", "es"),
    "FX.TS.01": ("Communication", "Sharing information clearly with coworkers, clients and the public, in speech and in writing.", "ts"),
    "FX.TS.02": ("Problem Solving", "Identifying problems and finding and carrying out workable solutions.", "ts"),
    "FX.TS.03": ("Teamwork", "Working cooperatively with others toward shared goals.", "ts"),
    "FX.TS.04": ("Attention to Detail", "Being careful and thorough when completing work tasks.", "ts"),
    "FX.KN.01": ("Computers and Electronics", "Knowledge of computer hardware and software, including applications and programming.", "kn"),
    "FX.KN.02": ("Mathematics", "Knowledge of arithmetic, algebra, geometry, calculus, statistics and their applications.", "kn"),
    "FX.KN.03": ("Medicine and Dentistry", "Knowledge of the information and techniques needed to diagnose and treat human injuries, diseases and deformities.", "kn"),
    "FX.KN.04": ("Customer and Personal Service", "Knowledge of principles and processes for providing customer and personal services.", "kn"),
    "FX.KN.05": ("Engineering and Technology", "Knowledge of the design, development and application of technology for specific purposes.", "kn"),
    "FX.KN.06": ("Design", "Knowledge of design techniques, tools and principles involved in producing plans, drawings and models.", "kn"),
    "FX.KN.07": ("Education and Training", "Knowledge of principles and methods for curriculum and training design and teaching.", "kn"),
    "FX.KN.08": ("Law and Government", "Knowledge of laws, legal codes, court procedures and precedents.", "kn"),
    "FX.KN.09": ("Economics and Accounting", "Knowledge of economic and accounting principles, financial markets, banking and reporting of financial data.", "kn"),
    "FX.KN.10": ("Sales and Marketing", "Knowledge of principles for showing, promoting and selling products or services, including marketing strategy and research.", "kn"),
    "FX.KN.11": ("Building and Construction", "Knowledge of materials, methods and tools used in the construction or repair of buildings, roads and other structures.", "kn"),
    "FX.KN.12": ("Biology", "Knowledge of plant and animal organisms, their tissues, cells and functions.", "kn"),
}

# code: title, description, tasks, software [(name, hot, in_demand)], ratings {element: importance}, job zone, job titles
OCC = {
    "15-1252.00": ("Software Developers",
                   "Research, design and develop computer and network software or specialized utility programs. Analyze user needs and develop software solutions, applying principles of computer science and mathematical analysis.",
                   ["Write, test and debug application code for new features.", "Analyze user requirements to design software solutions.", "Review code written by other developers and suggest improvements.",
                    "Design databases and data structures used by applications.", "Build automated unit and integration tests.", "Deploy and monitor applications in cloud environments."],
                   [("Python", 1, 1), ("Oracle Java", 1, 1), ("JavaScript", 1, 1), ("Git", 1, 0), ("Amazon Web Services AWS software", 1, 1), ("Docker", 1, 0), ("Structured query language SQL", 1, 1), ("Kubernetes", 1, 0)],
                   {"FX.ES.05": 4.5, "FX.ES.04": 4.0, "FX.ES.09": 3.9, "FX.ES.01": 3.8, "FX.ES.03": 3.2, "FX.ES.02": 3.1, "FX.TS.02": 4.2, "FX.TS.03": 3.5, "FX.KN.01": 4.7, "FX.KN.02": 3.6, "FX.KN.05": 3.4},
                   4, ["Software Engineer", "Application Developer", "Backend Developer", "Java Developer"]),
    "15-1254.00": ("Web Developers",
                   "Develop and implement websites, web applications, application databases and interactive web interfaces. Evaluate code to ensure it is properly structured and meets industry standards.",
                   ["Build responsive web pages and user interface components.", "Integrate front-end pages with back-end services and APIs.", "Optimize website performance and page load times.",
                    "Test websites for usability and cross-browser compatibility.", "Maintain website content and fix reported defects."],
                   [("JavaScript", 1, 1), ("React", 1, 1), ("HTML", 1, 0), ("Cascading style sheets CSS", 1, 0), ("Node.js", 1, 0), ("Git", 1, 0)],
                   {"FX.ES.05": 4.3, "FX.ES.04": 3.7, "FX.ES.01": 3.6, "FX.ES.02": 3.2, "FX.TS.02": 3.9, "FX.TS.04": 3.6, "FX.KN.01": 4.6, "FX.KN.06": 3.8},
                   3, ["Front End Developer", "Web Designer", "Full Stack Developer"]),
    "15-2051.00": ("Data Scientists",
                   "Develop and implement a set of techniques or analytics applications to transform raw data into meaningful information using data-oriented programming languages and visualization software. Apply data mining, data modeling, natural language processing and machine learning to extract and analyze information from large structured and unstructured datasets.",
                   ["Build predictive models using machine learning algorithms.", "Clean and prepare large datasets for analysis.", "Design experiments and analyze their statistical results.",
                    "Visualize findings and present insights to business stakeholders.", "Deploy and monitor models in production."],
                   [("Python", 1, 1), ("R", 1, 0), ("Structured query language SQL", 1, 1), ("TensorFlow", 1, 0), ("Tableau", 1, 0), ("Apache Spark", 1, 0), ("scikit-learn", 0, 0)],
                   {"FX.ES.03": 4.4, "FX.ES.05": 4.1, "FX.ES.04": 4.2, "FX.ES.10": 3.6, "FX.ES.02": 3.4, "FX.TS.02": 4.3, "FX.TS.01": 3.7, "FX.KN.02": 4.6, "FX.KN.01": 4.3},
                   5, ["Data Scientist", "Machine Learning Scientist", "Analytics Scientist"]),
    "29-1141.00": ("Registered Nurses",
                   "Assess patient health problems and needs, develop and implement nursing care plans, and maintain medical records. Administer nursing care to ill, injured, convalescent or disabled patients.",
                   ["Monitor and record patients' vital signs and symptoms.", "Administer medications and treatments as prescribed.", "Develop and update patient care plans.",
                    "Educate patients and families about treatment and home care.", "Coordinate care with physicians and other health professionals.", "Respond to medical emergencies on the unit."],
                   [("Epic Systems", 1, 1), ("Microsoft Office", 0, 0), ("MEDITECH software", 1, 0)],
                   {"FX.ES.06": 4.2, "FX.ES.04": 4.0, "FX.ES.08": 4.3, "FX.ES.01": 3.9, "FX.ES.07": 3.4, "FX.TS.01": 4.3, "FX.TS.04": 4.4, "FX.KN.03": 4.4, "FX.KN.04": 4.2, "FX.KN.12": 3.5},
                   3, ["Staff Nurse", "Charge Nurse", "Clinical Nurse"]),
    "13-2011.00": ("Accountants and Auditors",
                   "Examine, analyze and interpret accounting records to prepare financial statements, give advice or audit and evaluate statements prepared by others. Install or advise on systems of recording costs or other financial and budgetary data.",
                   ["Prepare financial statements and supporting schedules.", "Reconcile bank accounts and general ledger balances.", "Audit financial records for accuracy and compliance.",
                    "Prepare tax returns and ensure regulatory compliance.", "Advise management on internal controls and cost reduction."],
                   [("Microsoft Excel", 1, 1), ("Intuit QuickBooks", 1, 0), ("SAP software", 1, 1), ("Oracle NetSuite", 0, 0)],
                   {"FX.ES.03": 3.9, "FX.ES.01": 4.0, "FX.ES.04": 3.9, "FX.ES.02": 3.6, "FX.TS.04": 4.6, "FX.TS.02": 3.5, "FX.KN.09": 4.6, "FX.KN.02": 3.9, "FX.KN.08": 3.1},
                   4, ["Staff Accountant", "Auditor", "Tax Accountant"]),
    "13-1161.00": ("Market Research Analysts and Marketing Specialists",
                   "Research conditions in local, regional, national or online markets. Gather information to determine potential sales of a product or service, or plan a marketing or advertising campaign.",
                   ["Design surveys and collect consumer data.", "Analyze market trends and competitor activity.", "Plan and evaluate marketing campaigns.", "Prepare reports and presentations on market findings."],
                   [("Google Analytics", 1, 1), ("Microsoft Excel", 1, 0), ("Qualtrics", 0, 0), ("HubSpot", 1, 0)],
                   {"FX.ES.04": 3.9, "FX.ES.02": 3.8, "FX.ES.11": 3.5, "FX.ES.03": 3.2, "FX.TS.01": 4.1, "FX.KN.10": 4.4, "FX.KN.02": 3.4},
                   4, ["Market Research Analyst", "Marketing Specialist"]),
    "17-2051.00": ("Civil Engineers",
                   "Perform engineering duties in planning, designing and overseeing construction and maintenance of building structures and facilities, such as roads, railroads, airports, bridges, harbors, channels, dams, irrigation projects, pipelines and water and sewage systems.",
                   ["Design structural elements and foundations for buildings and bridges.", "Inspect construction sites to monitor progress and compliance.", "Estimate quantities and costs of materials.",
                    "Analyze survey reports and soil test results.", "Prepare construction drawings and specifications."],
                   [("Autodesk AutoCAD Civil 3D", 1, 1), ("Bentley MicroStation", 0, 0), ("Microsoft Project", 0, 0)],
                   {"FX.ES.03": 4.1, "FX.ES.04": 4.0, "FX.ES.06": 3.6, "FX.ES.10": 3.5, "FX.TS.02": 4.0, "FX.KN.05": 4.4, "FX.KN.11": 4.5, "FX.KN.06": 4.3, "FX.KN.02": 4.0},
                   4, ["Structural Engineer", "Site Engineer", "Project Engineer"]),
    "17-2141.00": ("Mechanical Engineers",
                   "Perform engineering duties in planning and designing tools, engines, machines and other mechanically functioning equipment. Oversee installation, operation, maintenance and repair of equipment.",
                   ["Design mechanical components and assemblies using CAD software.", "Run stress and thermal analyses on designs.", "Build and test prototypes.", "Investigate equipment failures to identify causes."],
                   [("Dassault Systemes SolidWorks", 1, 1), ("ANSYS", 1, 0), ("The MathWorks MATLAB", 1, 0), ("Autodesk AutoCAD", 1, 0)],
                   {"FX.ES.03": 4.1, "FX.ES.04": 3.9, "FX.ES.10": 3.8, "FX.TS.02": 4.0, "FX.KN.05": 4.6, "FX.KN.06": 4.4, "FX.KN.02": 4.1},
                   4, ["Design Engineer", "Product Engineer"]),
    "25-2021.00": ("Elementary School Teachers, Except Special Education",
                   "Teach academic and social skills to students at the elementary school level.",
                   ["Plan and deliver lessons in reading, writing, mathematics and science.", "Assess students' progress and prepare report cards.", "Manage classroom behavior and routines.",
                    "Meet with parents to discuss students' progress.", "Adapt teaching methods for students with different needs."],
                   [("Google Classroom", 1, 0), ("Microsoft PowerPoint", 0, 0)],
                   {"FX.ES.07": 4.6, "FX.ES.01": 3.8, "FX.ES.06": 4.0, "FX.ES.02": 3.7, "FX.TS.01": 4.5, "FX.KN.07": 4.5, "FX.KN.04": 3.6},
                   4, ["Elementary Teacher", "Primary School Teacher"]),
    "27-1024.00": ("Graphic Designers",
                   "Design or create graphics to meet specific commercial or promotional needs, such as packaging, displays or logos. May use a variety of mediums to achieve artistic or decorative effects.",
                   ["Create logos, brand identities and marketing materials.", "Prepare layouts for print and digital publications.", "Meet clients to understand design requirements.", "Review final proofs before printing."],
                   [("Adobe Photoshop", 1, 1), ("Adobe Illustrator", 1, 1), ("Adobe InDesign", 1, 0), ("Figma", 1, 0)],
                   {"FX.ES.04": 3.4, "FX.ES.02": 3.2, "FX.TS.01": 3.8, "FX.TS.04": 4.0, "FX.KN.06": 4.6, "FX.KN.10": 3.2},
                   3, ["Graphic Artist", "Visual Designer"]),
    "23-1011.00": ("Lawyers",
                   "Represent clients in criminal and civil litigation and other legal proceedings, draw up legal documents, or manage or advise clients on legal transactions.",
                   ["Research statutes and case law to prepare legal arguments.", "Draft contracts, pleadings and legal documents.", "Represent clients in court and negotiations.", "Advise clients on legal rights and obligations."],
                   [("LexisNexis", 1, 0), ("Westlaw", 1, 0), ("Microsoft Word", 0, 0)],
                   {"FX.ES.01": 4.6, "FX.ES.02": 4.5, "FX.ES.04": 4.5, "FX.ES.11": 4.2, "FX.TS.01": 4.5, "FX.KN.08": 4.8, "FX.KN.04": 3.6},
                   5, ["Attorney", "Legal Counsel"]),
    "15-1299.00": ("Computer Occupations, All Other",
                   "All computer occupations not listed separately.", [], [], {}, None, []),
    "29-9099.00": ("Healthcare Practitioners and Technical Workers, All Other",
                   "All healthcare practitioners and technical workers not listed separately.",
                   ["Provide health services within their scope of practice."], [], {}, None, []),
}
RATING_HEAD = ["O*NET-SOC Code", "Title", "Element ID", "Element Name", "Scale ID", "Scale Name", "Data Value", "N", "Standard Error",
               "Lower CI Bound", "Upper CI Bound", "Recommend Suppress", "Not Relevant", "Date", "Domain Source"]


def write(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    write(out / "occupation_data.csv", ["O*NET-SOC Code", "Title", "Description"], [[c, t, d] for c, (t, d, *_) in OCC.items()])
    tasks, sw, jt, jz = [], [], [], []
    rat = {"es": [], "ts": [], "kn": []}
    tid = 1
    for c, (t, _, tl, swl, ratings, zone, titles) in OCC.items():
        for i, task in enumerate(tl):
            tasks.append([c, t, tid, task, "Core" if i < 4 else "Supplemental", "", "08/2026", "Fixture"]); tid += 1
        for name, hot, dem in swl:
            sw.append([c, t, name, "FX.SW", "Fixture software category", "Y" if hot else "N", "Y" if dem else "N"])
        for e, imp in ratings.items():
            n, _, kind = ELEMENTS[e]
            rat[kind].append([c, t, e, n, "IM", "Importance", imp, 10, 0.2, imp - 0.4, imp + 0.4, "N", "", "08/2026", "Fixture"])
            rat[kind].append([c, t, e, n, "LV", "Level", round(imp * 1.2, 2), 10, 0.3, "", "", "N", "N", "08/2026", "Fixture"])
        for jtitle in titles:
            jt.append([c, t, jtitle, "", "08"])
        if zone:
            jz.append([c, t, zone, "08/2026", "Fixture"])
    write(out / "task_statements.csv", ["O*NET-SOC Code", "Title", "Task ID", "Task", "Task Type", "Incumbents Responding", "Date", "Domain Source"], tasks)
    write(out / "software_skills.csv", ["O*NET-SOC Code", "Title", "Workplace Example", "Element ID", "Element Name", "Hot Technology", "In Demand"], sw)
    write(out / "essential_skills.csv", RATING_HEAD, rat["es"])
    write(out / "transferable_skills.csv", RATING_HEAD, rat["ts"])
    write(out / "knowledge.csv", RATING_HEAD, rat["kn"])
    write(out / "job_titles.csv", ["O*NET-SOC Code", "Title", "Job Title", "Short Title", "Source(s)"], jt)
    write(out / "job_zones.csv", ["O*NET-SOC Code", "Title", "Job Zone", "Date", "Domain Source"], jz)
    write(out / "job_zone_reference.csv", ["Job Zone", "Name", "Experience", "Education", "Job Training", "Examples", "SVP Range"],
          [[z, f"Fixture Job Zone {z}", f"Fixture experience text for zone {z}.", f"Fixture education text for zone {z}.",
            f"Fixture training text for zone {z}.", "Fixture examples.", "Fixture"] for z in range(1, 6)])
    write(out / "scales_reference.csv", ["Scale ID", "Scale Name", "Minimum", "Maximum"], [["IM", "Importance", 1, 5], ["LV", "Level", 0, 7]])
    write(out / "content_model_reference.csv", ["Element ID", "Element Name", "Description"], [[e, n, d] for e, (n, d, _) in ELEMENTS.items()])
    (out / "FIXTURE_NOT_ONET_DATA.txt").write_text(__doc__, encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
