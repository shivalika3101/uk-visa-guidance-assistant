# Every GOV.UK page the chatbot knows about, and which visa route it belongs to.
PAGES =[
    #student visa
    ('/student-visa', 'student'),
    ('/guidance/immigration-rules/immigration-rules-appendix-student', 'student'),
    ('/government/publications/student-sponsor-guidance', 'student'),
    ('/government/publications/register-of-licensed-sponsors-students', 'student'),
        ("/guidance/academic-technology-approval-scheme", "student"),
    #Graduate Visa
    ('/graduate-visa','graduate'),
    ('/guidance/immigration-rules/immigration-rules-appendix-graduate', 'graduate'),

    #Skilled Worker Visa
    ("/skilled-worker-visa", "skilled_worker"),
    ("/guidance/immigration-rules/immigration-rules-appendix-skilled-worker", "skilled_worker"),
    ("/guidance/immigration-rules/immigration-rules-appendix-skilled-occupations", "skilled_worker"),
    ("/government/publications/register-of-licensed-sponsors-workers", "skilled_worker"),
    ("/government/publications/skilled-worker-visa-going-rates-for-eligible-occupations", "skilled_worker"),
    ("/government/publications/skilled-worker-visa-immigration-salary-list", "skilled_worker"),
    ("/government/publications/skilled-worker-visa-eligible-occupations", "skilled_worker"),
    ("/government/publications/skilled-worker-visa-temporary-shortage-list", "skilled_worker"),
    ("/uk-visa-sponsorship-employers", "skilled_worker"),

    #Rules that apply to several routes
    ("/guidance/immigration-rules/immigration-rules-appendix-english-language", "general"),
    ("/guidance/immigration-rules/immigration-rules-appendix-finance", "general"),
    ("/guidance/immigration-rules/immigration-rules-introduction", "general"),
    ("/healthcare-immigration-application", "general"),
    ("/evisa", "general"),
    ("/tb-test-visa", "general"),
    ("/government/publications/visa-regulations-revised-table", "general"),
    ("/government/collections/immigration-rules-statement-of-changes", "general"),
]


API_URL = "https://www.gov.uk/api/content"
SITE_URL = "https://www.gov.uk"
RAW_DIR = "data/raw"
