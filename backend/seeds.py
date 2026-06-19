"""Seed data for Specializations and Default Configurations."""

SPECIALIZATIONS_SEED = [
    {
        "code": "tech",
        "name_ar": "التقنية",
        "name_en": "Technology",
        "sub": [
            {"code": "backend", "name_ar": "هندسة Backend", "name_en": "Backend Engineering", "competencies": ["Python", "Java", "Node.js", "Databases", "API Design", "System Design", "DevOps Basics"]},
            {"code": "frontend", "name_ar": "هندسة Frontend", "name_en": "Frontend Engineering", "competencies": ["JavaScript", "React", "CSS", "UX", "Performance", "Accessibility"]},
            {"code": "fullstack", "name_ar": "هندسة Fullstack", "name_en": "Fullstack Engineering", "competencies": ["Frontend", "Backend", "Databases", "Deployment", "Testing"]},
            {"code": "data", "name_ar": "هندسة البيانات", "name_en": "Data Engineering", "competencies": ["SQL", "Python", "ETL", "Spark", "Cloud Data", "Modeling"]},
            {"code": "ai_ml", "name_ar": "الذكاء الاصطناعي و التعلم الآلي", "name_en": "AI/ML", "competencies": ["ML Algorithms", "Deep Learning", "Python", "Statistics", "MLOps"]},
            {"code": "devops", "name_ar": "DevOps و البنية التحتية", "name_en": "DevOps/Cloud", "competencies": ["AWS", "Kubernetes", "CI/CD", "Terraform", "Monitoring"]},
            {"code": "mobile", "name_ar": "تطوير تطبيقات الجوال", "name_en": "Mobile Development", "competencies": ["iOS", "Android", "React Native", "Flutter"]},
            {"code": "security", "name_ar": "أمن المعلومات", "name_en": "Cybersecurity", "competencies": ["AppSec", "Network Security", "Compliance", "Pentesting"]},
        ],
    },
    {
        "code": "hr",
        "name_ar": "الموارد البشرية",
        "name_en": "Human Resources",
        "sub": [
            {"code": "talent_acquisition", "name_ar": "استقطاب المواهب", "name_en": "Talent Acquisition", "competencies": ["Sourcing", "Interviewing", "Employer Branding", "ATS"]},
            {"code": "hr_business_partner", "name_ar": "شريك أعمال HR", "name_en": "HR Business Partner", "competencies": ["Org Design", "Performance Management", "Change Mgmt"]},
            {"code": "compensation_benefits", "name_ar": "التعويضات و المزايا", "name_en": "Compensation & Benefits", "competencies": ["Salary Benchmarking", "Benefits Design", "Payroll"]},
            {"code": "learning_development", "name_ar": "التعلم و التطوير", "name_en": "Learning & Development", "competencies": ["Training Design", "LMS", "Coaching"]},
        ],
    },
    {
        "code": "finance",
        "name_ar": "المالية",
        "name_en": "Finance",
        "sub": [
            {"code": "accounting", "name_ar": "المحاسبة", "name_en": "Accounting", "competencies": ["GAAP/IFRS", "Audit", "Tax", "ERP"]},
            {"code": "fp_a", "name_ar": "التخطيط و التحليل المالي", "name_en": "FP&A", "competencies": ["Financial Modeling", "Budgeting", "Forecasting"]},
            {"code": "investment_banking", "name_ar": "الخدمات المصرفية الاستثمارية", "name_en": "Investment Banking", "competencies": ["Valuation", "M&A", "Capital Markets"]},
            {"code": "treasury", "name_ar": "الخزانة", "name_en": "Treasury", "competencies": ["Cash Management", "FX", "Risk"]},
        ],
    },
    {
        "code": "engineering",
        "name_ar": "الهندسة",
        "name_en": "Engineering",
        "sub": [
            {"code": "civil", "name_ar": "الهندسة المدنية", "name_en": "Civil Engineering", "competencies": ["Structural Design", "Project Mgmt", "AutoCAD"]},
            {"code": "mechanical", "name_ar": "الهندسة الميكانيكية", "name_en": "Mechanical Engineering", "competencies": ["CAD", "Thermodynamics", "Manufacturing"]},
            {"code": "electrical", "name_ar": "الهندسة الكهربائية", "name_en": "Electrical Engineering", "competencies": ["Circuit Design", "Power Systems", "Control"]},
            {"code": "industrial", "name_ar": "الهندسة الصناعية", "name_en": "Industrial Engineering", "competencies": ["Lean", "Six Sigma", "Operations Research"]},
        ],
    },
    {
        "code": "marketing",
        "name_ar": "التسويق",
        "name_en": "Marketing",
        "sub": [
            {"code": "digital_marketing", "name_ar": "التسويق الرقمي", "name_en": "Digital Marketing", "competencies": ["SEO", "SEM", "Social Media", "Content"]},
            {"code": "brand_management", "name_ar": "إدارة العلامة التجارية", "name_en": "Brand Management", "competencies": ["Strategy", "Positioning", "Campaigns"]},
            {"code": "product_marketing", "name_ar": "تسويق المنتجات", "name_en": "Product Marketing", "competencies": ["GTM", "Messaging", "Competitive Analysis"]},
        ],
    },
    {
        "code": "sales",
        "name_ar": "المبيعات",
        "name_en": "Sales",
        "sub": [
            {"code": "b2b_sales", "name_ar": "مبيعات B2B", "name_en": "B2B Sales", "competencies": ["Enterprise Sales", "CRM", "Pipeline Mgmt"]},
            {"code": "sales_engineering", "name_ar": "الهندسة البيعية", "name_en": "Sales Engineering", "competencies": ["Technical Demos", "Solution Design"]},
            {"code": "account_management", "name_ar": "إدارة الحسابات", "name_en": "Account Management", "competencies": ["Renewals", "Upsell", "Relationships"]},
        ],
    },
    {
        "code": "operations",
        "name_ar": "العمليات",
        "name_en": "Operations",
        "sub": [
            {"code": "supply_chain", "name_ar": "سلسلة الإمداد", "name_en": "Supply Chain", "competencies": ["Logistics", "Procurement", "Inventory"]},
            {"code": "project_management", "name_ar": "إدارة المشاريع", "name_en": "Project Management", "competencies": ["PMP", "Agile", "Scrum", "Risk Mgmt"]},
            {"code": "business_operations", "name_ar": "عمليات الأعمال", "name_en": "Business Operations", "competencies": ["Process Improvement", "Analytics", "Strategy"]},
        ],
    },
    {
        "code": "consulting",
        "name_ar": "الاستشارات",
        "name_en": "Consulting",
        "sub": [
            {"code": "management_consulting", "name_ar": "استشارات إدارية", "name_en": "Management Consulting", "competencies": ["Strategy", "Problem Solving", "Analytics"]},
            {"code": "it_consulting", "name_ar": "استشارات تقنية", "name_en": "IT Consulting", "competencies": ["Architecture", "Digital Transformation", "ERP"]},
        ],
    },
]


# Default Configuration Policies (editable from Admin Panel)
DEFAULT_CONFIGS = [
    # LinkedIn Policy
    {"key": "linkedin.experience_threshold_years", "value": 3, "category": "verification", "description": "سنوات الخبرة التي تجعل LinkedIn إلزامياً"},
    {"key": "linkedin.exception_enabled", "value": True, "category": "verification", "description": "تمكين طلب الاستثناء الإداري"},
    {"key": "linkedin.exception_sla_hours", "value": 72, "category": "verification", "description": "أقصى وقت لمراجعة طلب استثناء"},

    # Assessment
    {"key": "assessment.passing_score", "value": 70, "category": "assessment", "description": "درجة النجاح الافتراضية"},
    {"key": "assessment.question_count", "value": 15, "category": "assessment", "description": "عدد أسئلة التقييم"},
    {"key": "assessment.time_per_question_sec", "value": 120, "category": "assessment", "description": "الوقت لكل سؤال بالثواني"},
    {"key": "assessment.retry_cooldown_days", "value": 30, "category": "assessment", "description": "أيام الانتظار قبل إعادة المحاولة"},

    # Career Readiness Score weights (must sum to 1.0)
    {"key": "crs.weight.expert", "value": 0.50, "category": "scoring", "description": "وزن تقييم الخبير"},
    {"key": "crs.weight.ai_video", "value": 0.30, "category": "scoring", "description": "وزن تحليل AI للفيديو"},
    {"key": "crs.weight.assessment", "value": 0.20, "category": "scoring", "description": "وزن التقييم الذكي"},

    # CRS thresholds
    {"key": "crs.threshold.passed", "value": 80, "category": "scoring", "description": "عتبة النجاح"},
    {"key": "crs.threshold.needs_development", "value": 60, "category": "scoring", "description": "عتبة التطوير"},
    {"key": "crs.needs_development_window_days", "value": 90, "category": "scoring", "description": "نافذة التطوير بالأيام"},

    # Verified Resume
    {"key": "verified_resume.validity_months", "value": 12, "category": "verification", "description": "صلاحية البروفايل الموثق"},

    # Employer Verification
    {"key": "employer.email_blacklist", "value": ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "live.com", "aol.com"], "category": "verification", "description": "نطاقات إيميل غير مقبولة"},
    {"key": "employer.require_domain_match", "value": True, "category": "verification", "description": "نطاق الإيميل = نطاق الموقع"},
    {"key": "employer.auto_approve_threshold", "value": 0.8, "category": "verification", "description": "حد الموافقة التلقائية"},

    # Training Provider Verification
    {"key": "training_provider.email_blacklist", "value": ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com"], "category": "verification"},
    {"key": "training_provider.require_domain_match", "value": True, "category": "verification"},
    {"key": "training_provider.auto_approve_threshold", "value": 0.8, "category": "verification"},

    # AI Provider
    {"key": "ai.provider.primary", "value": "emergent", "category": "ai", "description": "مزود AI الأساسي (emergent/bedrock/openai)"},
    {"key": "ai.model.cv_analysis", "value": "openai/gpt-5.2", "category": "ai"},
    {"key": "ai.model.assessment_generation", "value": "openai/gpt-5.2", "category": "ai"},
    {"key": "ai.model.interview_analysis", "value": "openai/gpt-5.2", "category": "ai"},
]
