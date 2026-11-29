from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import html
import io
import json
import os
import re
import threading
import time
import urllib.parse
import warnings
from typing import Callable, Dict, List, Optional, Tuple

import requests

warnings.filterwarnings("ignore", message=r".*renamed.*", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning, module=r"^duckduckgo_search.*")

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


IMAGE_SLOT_KEYS = [
    "hero", "about", "item_1", "item_2", "item_3", "item_4", "item_5", "item_6", "item_7", "item_8", "gallery_1"
]

_WATERMARK_OR_BAD_IMAGE_TERMS = (
    "shutterstock", "istockphoto", "alamy", "gettyimages", "dreamstime",
    "123rf", "depositphotos", "vecteezy", "watermark", "coat_of_arms",
    "diagram", "map_of", "locator_map", "flag_of", "signature", "favicon", "sprite",
    "menu", "flyer", "poster", "template", "brochure", "infographic",
    "pricelist", "price-list", "printable", "clipart", "canva", "mockup"
)

_DOMAIN_BROAD_PHOTO_HINTS = {
    "restaurant": "gourmet plated food",
    "cafe": "coffee latte pastry",
    "shop": "minimalist lifestyle product",
    "hospital": "modern medical clinic",
    "education": "university library campus",
    "realestate": "modern luxury house",
    "travel": "scenic beach mountain",
    "saas": "modern software office",
    "gaming": "gaming setup neon",
    "fitness": "gym workout weights",
    "portfolio": "creative desk workspace",
    "salon": "luxury spa massage",
    "automotive": "sports car showroom",
    "blog": "coffee notebook desk",
}

LAST_PROJECT_INDEX_FILE = os.path.join(os.path.expanduser("~"), ".jarvis_projects_index.json")

_COLOR_PALETTE_MAP = {
    "red": ("#ef4444", "#b91c1c"),
    "crimson": ("#dc2626", "#991b1b"),
    "blue": ("#3b82f6", "#1d4ed8"),
    "sky": ("#0ea5e9", "#0369a1"),
    "indigo": ("#6366f1", "#4338ca"),
    "green": ("#22c55e", "#15803d"),
    "emerald": ("#10b981", "#047857"),
    "teal": ("#14b8a6", "#0f766e"),
    "gold": ("#eab308", "#a16207"),
    "amber": ("#f59e0b", "#b45309"),
    "orange": ("#f97316", "#c2410c"),
    "purple": ("#8b5cf6", "#6d28d9"),
    "violet": ("#7c3aed", "#5b21b6"),
    "pink": ("#ec4899", "#be185d"),
    "rose": ("#f43f5e", "#be123c"),
}


def _build_domain_profiles() -> List[Dict]:
    return [
        {
            "domain": "restaurant",
            "keywords": ["restaurant", "restunt", "resturant", "restudent", "dining", "kitchen", "grill", "dhaba", "eatery", "food", "pizza", "burger", "sushi", "biryani"],
            "brand_default": "Saffron & Ember Kitchen",
            "tagline": "Wood-fired signature dishes, bold spices, fresh seasonal produce, and seamless online dining.",
            "accent": "#e07a22",
            "accent_dark": "#b45309",
            "bg": "#0e1015",
            "surface": "#171a22",
            "text": "#f8fafc",
            "muted": "#b4bcc9",
            "page_label": "Menu",
            "page_file": "menu.html",
            "cta_primary": "Order Food Online",
            "cta_secondary": "Book a Table",
            "order_verb": "Add to Order",
            "queries": [
                "upscale modern restaurant dining room warm lighting",
                "executive chef plating gourmet dish restaurant kitchen",
                "wood fired margherita burrata pizza basil food photography",
                "hyderabadi chicken dum biryani saffron basmati rice pot",
                "truffle wild mushroom tagliatelle pasta gourmet bowl",
                "gourmet double smash burger brioche fries plate",
                "tandoori smoky grilled chicken skewers platter",
                "crispy spiced paneer tikka appetizer restaurant dish",
                "molten dark chocolate lava cake gelato dessert",
                "fresh citrus rosemary mocktail drink restaurant glass",
            ],
            "items": [
                ("Wood-Fired Margherita Pizza", "Wood-Fired", "$14.50", "48-hour fermented sourdough crust topped with San Marzano tomatoes, fior di latte mozzarella, and basil.", "Chef Special"),
                ("Royal Saffron Dum Biryani", "Mains", "$17.90", "Slow-cooked aromatic basmati rice layered with caramelized onions, whole spices, and herb raita.", "Bestseller"),
                ("Truffle Wild Mushroom Pasta", "Pasta", "$16.50", "Hand-cut tagliatelle tossed in roasted porcini cream, black truffle oil, and aged parmesan.", "Signature"),
                ("Smoky Chargrilled Smash Burger", "Burgers", "$13.50", "Double seared patties, aged cheddar, caramelized shallots, house pickle, and brioche bun.", "Popular"),
                ("Tandoori Fire Paneer Platter", "Starters", "$12.50", "Charred cottage cheese skewers marinated in Kashmiri chili, hung curd, and smoked cumin.", "Veg"),
                ("Ember-Roasted Herb Half Chicken", "Mains", "$19.50", "Oak-fired free-range chicken served with garlic mash, blistered tomatoes, and rosemary jus.", "High Protein"),
                ("Molten Belgian Chocolate Fondant", "Desserts", "$9.50", "Warm dark chocolate cake with liquid ganache core paired with vanilla bean gelato.", "Sweet"),
                ("Spiced Blood Orange Spritz", "Beverages", "$7.50", "Sparkling blood orange reduction muddled with fresh rosemary, ginger zest, and botanicals.", "Zero-Proof"),
            ],
            "highlights": [
                ("30 Min Delivery", "Hot insulated packaging straight from our open hearth"),
                ("4.9 ★ Rated", "Over 2,400 verified five-star guest dining reviews"),
                ("Fresh Daily", "100% locally sourced seasonal produce & house spices"),
            ],
            "faqs": [
                ("Do you support live online ordering and table booking?", "Yes! Add any dish directly to your Order Bag to place pickup or home delivery orders, or reserve a table via our Contact page."),
                ("Are vegetarian, vegan, and gluten-free options marked?", "Every menu item clearly displays dietary tags such as Veg, Popular, and Chef Special, and our kitchen handles custom allergy requests."),
                ("How fast is local delivery?", "Average doorstep delivery takes 25–35 minutes with real-time order tracking inside your customer account."),
            ],
        },
        {
            "domain": "cafe",
            "keywords": ["cafe", "coffee", "espresso", "bakery", "roast", "latte", "tea house", "bistro", "patisserie"],
            "brand_default": "Roast & Velvet Cafe",
            "tagline": "Small-batch single-origin coffee, flaky artisan pastries, and sunlit workspaces built for calm mornings.",
            "accent": "#c87d4b",
            "accent_dark": "#9c5930",
            "bg": "#120f0d",
            "surface": "#1c1613",
            "text": "#f7f2ec",
            "muted": "#c2b5a8",
            "page_label": "Menu",
            "page_file": "menu.html",
            "cta_primary": "Order Coffee & Pastry",
            "cta_secondary": "Reserve a Booth",
            "order_verb": "Add to Order",
            "queries": [
                "cozy modern specialty coffee shop cafe interior warm lights",
                "barista pouring latte art specialty espresso coffee",
                "golden brown butter croissants artisan bakery tray",
                "iced caramel cold brew espresso coffee glass cafe",
                "ceremonial iced matcha latte cup cafe table",
                "avocado sourdough toast poached egg cafe brunch plate",
                "chocolate chip walnut cookie pastry coffee shop",
                "tiramisu espresso layered cake slice plate",
                "berry smoothie acai bowl cafe breakfast",
                "freshly roasted specialty coffee beans pour over kettle",
            ],
            "items": [
                ("Brown Butter Croissant", "Pastry", "$4.50", "72-hour laminated French butter pastry baked golden every morning at 6:00 AM.", "Fresh Baked"),
                ("Iced Kyoto Cold Brew", "Cold Coffee", "$5.50", "18-hour slow-steeped Ethiopian cold brew layered with velvety oat cream.", "Refreshing"),
                ("Ceremonial Matcha Latte", "Tea & Matcha", "$5.75", "First-harvest Uji matcha whisked to order over steamed almond or whole milk.", "Antioxidant"),
                ("Avocado Sourdough Tartine", "Brunch", "$9.50", "Toasted country sourdough, smashed Hass avocado, chili crisp, and microgreens.", "Popular"),
                ("Dark Choco Sea Salt Cookie", "Pastry", "$3.95", "Warm gooey 70% dark chocolate chunk cookie finished with flaky Maldon salt.", "Warm"),
                ("Classic Espresso Tiramisu", "Desserts", "$7.50", "Savoiardi biscuits soaked in double espresso layered with whipped mascarpone.", "Signature"),
                ("Wild Berry Acai Bowl", "Breakfast", "$10.50", "Organic acai blend topped with toasted granola, banana, chia seeds, and wild honey.", "Healthy"),
                ("Velvet Cardamom Cortado", "Espresso", "$4.95", "Double ristretto shot balanced with steamed micro-foam and aromatic green cardamom.", "Barista Pick"),
            ],
            "highlights": [
                ("Roasted Weekly", "Direct-trade 100% Arabica beans in micro-lots"),
                ("15 Min Pickup", "Skip the morning rush with express mobile ordering"),
                ("High-Speed Wi-Fi", "Quiet sunlit booths with power outlets at every seat"),
            ],
            "faqs": [
                ("Can I pre-order coffee for instant pickup?", "Yes — add your drinks and pastries to the Order Bag, pick Express Pickup at checkout, and your cup will be hot at the bar."),
                ("Do you offer oat, almond, and soy milk?", "All espresso and matcha beverages can be customized with oat, almond, soy, or whole milk at no extra wait."),
                ("Are power outlets and Wi-Fi available for work?", "Every booth features fast fiber Wi-Fi and dual USB-C/AC power sockets."),
            ],
        },
        {
            "domain": "shop",
            "keywords": ["shop", "store", "ecommerce", "e-commerce", "boutique", "fashion", "clothing", "watch", "jewelry", "flower", "book", "electronics", "gadgets"],
            "brand_default": "Atelier Curated Store",
            "tagline": "Modern everyday essentials crafted with honest materials, backed by fast doorstep shipping.",
            "accent": "#e11d48",
            "accent_dark": "#be123c",
            "bg": "#110f12",
            "surface": "#1c181d",
            "text": "#faf7f9",
            "muted": "#b8aeb5",
            "page_label": "Catalog",
            "page_file": "menu.html",
            "cta_primary": "Shop Collection",
            "cta_secondary": "Track Orders",
            "order_verb": "Add to Cart",
            "queries": [
                "minimalist modern boutique retail store interior lighting",
                "artisan handcrafted design studio workshop table",
                "minimalist luxury wristwatch leather strap product",
                "canvas tote bag minimalist fashion lifestyle",
                "wireless over ear headphones sleek product photography",
                "handcrafted ceramic mug stoneware minimal home",
                "polaroid camera leather strap lifestyle",
                "minimalist white sneakers studio shot",
                "scented soy candle amber jar cozy home",
                "gift boxes curated packaging boutique shelf",
            ],
            "items": [
                ("Chronograph Field Watch", "Watches", "$165.00", "Sapphire crystal face, brushed 316L steel case, and quick-release Italian strap.", "Bestseller"),
                ("Waxed Canvas Weekender Tote", "Bags", "$64.00", "Heavyweight water-repellent canvas with padded 16-inch laptop compartment.", "New"),
                ("Studio Wireless ANC Headphones", "Audio", "$189.00", "40-hour battery life, crisp acoustic tuning, and plush memory foam earcups.", "Tech Pick"),
                ("Stoneware Ceramic Pour Set", "Home", "$72.00", "Hand-thrown matte stoneware carafe paired with two insulated tasting cups.", "Craft"),
                ("Analog Instant Travel Camera", "Lifestyle", "$129.00", "Precision glass lens, auto-exposure flash, and vintage matte charcoal chassis.", "Trending"),
                ("Minimalist Court Sneakers", "Footwear", "$115.00", "Full-grain leather upper on cushioned recycled natural rubber outsoles.", "Comfort"),
                ("Cedarwood & Vetiver Candle", "Home", "$34.00", "45-hour clean soy-coconut wax burn infused with cold-pressed essential oils.", "Gift"),
                ("Curated Gift Box Bundle", "Bundles", "$95.00", "Signature packaging with ribbon, handwritten note card, and express shipping.", "Bundle"),
            ],
            "highlights": [
                ("Free Express Ship", "Complimentary 2-day shipping on all orders over $75"),
                ("30-Day Returns", "Hassle-free doorstep pickup and instant refund"),
                ("2-Year Warranty", "Every craft item protected against manufacturing defects"),
            ],
            "faqs": [
                ("How do I track my online order?", "Sign in to your account and open the Orders tab inside your profile modal to view every confirmed order ID."),
                ("Which payment methods are accepted?", "We support Cards, UPI / Digital Wallets, and Cash on Delivery at checkout."),
                ("Can I apply a promo discount?", "Try code WELCOME10 inside your Cart Drawer to unlock an instant 10% savings."),
            ],
        },
        {
            "domain": "hospital",
            "keywords": ["hospital", "clinic", "medical", "doctor", "healthcare", "dental", "dentist", "pharmacy", "health"],
            "brand_default": "Aurelia Care Medical",
            "tagline": "Board-certified specialists, modern diagnostic labs, and 24/7 digital appointment booking.",
            "accent": "#0284c7",
            "accent_dark": "#0369a1",
            "bg": "#08121a",
            "surface": "#0f202d",
            "text": "#f0f9ff",
            "muted": "#94b8cc",
            "page_label": "Services",
            "page_file": "menu.html",
            "cta_primary": "Book Care Service",
            "cta_secondary": "Emergency Info",
            "order_verb": "Book Slot",
            "queries": [
                "modern bright hospital medical clinic atrium architecture",
                "friendly physician doctor stethoscope consultation",
                "cardiology heart health modern medical equipment",
                "clean dental care clinic modern treatment room",
                "clinical laboratory blood diagnostics microscope",
                "pediatric doctor smiling medical checkup clinic",
                "modern MRI imaging scan hospital radiology room",
                "pharmacy wellness medicine counter clean interior",
                "physical therapy rehabilitation clinic studio",
                "medical hospital team doctors collaborating",
            ],
            "items": [
                ("Comprehensive Heart Screening", "Cardiology", "$120.00", "12-lead ECG, echocardiogram, lipid profile, and cardiologist review.", "Priority"),
                ("Dental Hygiene & 3D Checkup", "Dental", "$75.00", "Digital low-radiation imaging, ultrasonic scaling, and enamel care.", "Popular"),
                ("Full-Body Lab Diagnostic Panel", "Diagnostics", "$95.00", "65-biomarker blood analysis with same-day digital portal results.", "2h Reports"),
                ("Pediatric Wellness Consultation", "Pediatrics", "$65.00", "Growth milestones, seasonal immunizations, and specialist pediatrician care.", "Family"),
                ("Digital Radiology & MRI Scan", "Imaging", "$210.00", "High-definition quiet-bore MRI scan reviewed by senior radiologists.", "Precise"),
                ("Pharmacy Home Rx Pack", "Pharmacy", "$40.00", "Pharmacist-verified prescriptions delivered sealed to your doorstep.", "Doorstep"),
                ("Sports Rehab & Physiotherapy", "Rehab", "$85.00", "Targeted mobility therapy, posture assessment, and recovery plans.", "Recovery"),
                ("Executive Annual Checkup", "Preventive", "$180.00", "Full head-to-toe specialist evaluation paired with nutrition guidance.", "Complete"),
            ],
            "highlights": [
                ("45+ Specialists", "Experienced consultants across 12 clinical departments"),
                ("Same-Day Reports", "Secure patient login for reports and prescriptions"),
                ("24/7 Emergency", "Rapid trauma unit and round-the-clock ambulance dispatch"),
            ],
            "faqs": [
                ("How do I book a medical consultation online?", "Select any screening or consultation card, add it to your Booking Bag, choose your preferred time, and confirm checkout."),
                ("Are lab reports accessible online?", "Yes — log in with your registered patient account to view past bookings and report updates."),
                ("Is 24/7 emergency care available?", "Yes, our emergency department operates continuously every day of the year."),
            ],
        },
        {
            "domain": "education",
            "keywords": ["school", "college", "university", "academy", "course", "courses", "education", "tuition", "coaching", "learning", "edtech"],
            "brand_default": "Luminis Tech Academy",
            "tagline": "Mentor-led bootcamps, real-world coding projects, and career-ready certifications.",
            "accent": "#6366f1",
            "accent_dark": "#4338ca",
            "bg": "#0b0d1a",
            "surface": "#14182e",
            "text": "#f5f7ff",
            "muted": "#a5add1",
            "page_label": "Courses",
            "page_file": "menu.html",
            "cta_primary": "Enroll in Courses",
            "cta_secondary": "Talk to Advisor",
            "order_verb": "Enroll Now",
            "queries": [
                "modern university campus glass library students",
                "software engineering mentor teaching students laptop",
                "full stack coding developer monitor workspace",
                "artificial intelligence neural network technology screen",
                "ui ux product design wireframe tablet studio",
                "science chemistry laboratory university students",
                "cybersecurity code terminal monitor dark desk",
                "robotics engineering workshop students building",
                "students collaborating study lounge modern campus",
                "graduation academic success lecture hall",
            ],
            "items": [
                ("Full-Stack Web Engineering", "Engineering", "$199.00", "Master HTML5, Bootstrap, JavaScript, React, APIs, and live cloud deployment.", "Bestseller"),
                ("Applied Python & AI Systems", "AI & Data", "$229.00", "Build production Python tools, RAG assistants, and machine learning models.", "Top Rated"),
                ("UI/UX Product Design Studio", "Design", "$149.00", "Design systems, Figma prototyping, accessibility audits, and real case studies.", "Mentor-Led"),
                ("Data Structures & Algorithms", "CS Core", "$129.00", "Crack technical interviews with visual problem solving and weekly mock rounds.", "Interview"),
                ("Cloud & Cybersecurity Labs", "Security", "$179.00", "Hands-on defense labs, Docker containers, Linux hardening, and DevSecOps.", "Certified"),
                ("Robotics & Embedded C++", "Hardware", "$189.00", "Microcontrollers, sensor fusion, and autonomous robotics capstone builds.", "Lab Access"),
                ("Digital Marketing & Growth", "Business", "$119.00", "SEO architecture, analytics funnels, conversion copy, and launch campaigns.", "Practical"),
                ("1-on-1 Career Mentorship Pass", "Mentorship", "$79.00", "Portfolio reviews, GitHub polish, and live mock technical interviews.", "Add-On"),
            ],
            "highlights": [
                ("94% Placement", "Alumni building at top product startups and global teams"),
                ("Live Feedback", "Direct mentor code reviews every single week"),
                ("Verified Certs", "Shareable project portfolio & completion credentials"),
            ],
            "faqs": [
                ("Can I enroll in multiple courses together?", "Yes! Add any courses to your Enrollment Bag and apply code WELCOME10 at checkout."),
                ("Are beginner-friendly tracks included?", "Every foundational track starts from zero prerequisites with guided exercises."),
                ("Do I get lifetime access to recordings?", "Yes, all enrolled students keep permanent access to lessons, notes, and community Discord."),
            ],
        },
        {
            "domain": "realestate",
            "keywords": ["real estate", "realestate", "property", "apartment", "housing", "villa", "architecture", "interior", "construction"],
            "brand_default": "Crestline Residences",
            "tagline": "Curated architectural homes, commercial spaces, and guided property tours.",
            "accent": "#eab308",
            "accent_dark": "#a16207",
            "bg": "#0e1014",
            "surface": "#181c24",
            "text": "#f8fafc",
            "muted": "#b0b7c3",
            "page_label": "Listings",
            "page_file": "menu.html",
            "cta_primary": "Browse Listings",
            "cta_secondary": "Schedule Viewing",
            "order_verb": "Book Tour",
            "queries": [
                "modern luxury glass house twilight architecture pool",
                "minimalist penthouse living room glass city view",
                "modern chef kitchen marble island interior design",
                "luxury master bedroom balcony view interior",
                "modern commercial office glass tower city",
                "courtyard villa garden modern architecture",
                "minimalist Scandinavian apartment studio interior",
                "backyard infinity pool modern home patio",
                "architectural blueprint desk design studio",
                "modern apartment lobby concierge marble desk",
            ],
            "items": [
                ("Skyline Glass Penthouse", "Luxury", "$950.00", "Private tour pass with priority architect walk-through and floorplan dossier.", "Featured"),
                ("Oakwood Chef Kitchen Villa", "Villas", "$450.00", "4-bedroom sunlit home featuring marble island and landscaped courtyard.", "Exclusive"),
                ("Harborview Modern Loft", "Apartments", "$250.00", "High-ceiling brick loft steps from transit, cafes, and waterfront parks.", "New"),
                ("Crest Commercial Tower Suite", "Commercial", "$350.00", "LEED-certified turnkey office floors ready for scaling product teams.", "Business"),
                ("Meadows Poolside Residence", "Villas", "$550.00", "Indoor-outdoor glass sliders opening to solar-heated lap pool and deck.", "Hot"),
                ("Nordic Minimalist Studio", "Apartments", "$150.00", "Bright starter flat with custom oak storage and energy-smart climate.", "Value"),
                ("Turnkey Interior Consultation", "Services", "$199.00", "On-site architectural lighting, material palette, and furniture layout plan.", "Advisory"),
                ("Legal Title & Inspection Pack", "Advisory", "$299.00", "End-to-end structural audit and clear legal title verification dossier.", "Verified"),
            ],
            "highlights": [
                ("100% Verified", "Every property undergoes clean legal & structural audit"),
                ("Instant Tours", "Schedule private in-person or 4K video walkthroughs"),
                ("Zero Hidden Fees", "Transparent advisory and financing coordination"),
            ],
            "faqs": [
                ("What does the Tour Booking checkout reserve?", "It schedules your private guided property viewing slot and sends floorplan PDFs directly."),
                ("Are commercial and residential leases supported?", "Yes, we represent both buy/sell titles and long-term turnkey commercial suites."),
                ("Can I compare properties before visiting?", "Save multiple listings into your Selection Drawer and bring them all to one scheduled visit."),
            ],
        },
        {
            "domain": "travel",
            "keywords": ["travel", "hotel", "resort", "tourism", "tour", "vacation", "holiday", "flight", "booking", "trip"],
            "brand_default": "Meridian Escapes",
            "tagline": "Boutique stays, handcrafted itineraries, and instant online holiday booking.",
            "accent": "#14b8a6",
            "accent_dark": "#0f766e",
            "bg": "#071315",
            "surface": "#0f2326",
            "text": "#f0fdfa",
            "muted": "#99c2bd",
            "page_label": "Packages",
            "page_file": "menu.html",
            "cta_primary": "Book Trip Packages",
            "cta_secondary": "Plan Custom Trip",
            "order_verb": "Book Package",
            "queries": [
                "luxury beachfront resort pool palm trees sunset",
                "scenic mountain cabin cozy travel lodge alps",
                "boutique hotel ocean view suite interior",
                "historic coastal cliffside town Mediterranean sea",
                "tropical island lagoon clear blue water villas",
                "mountain trekking sunrise scenic trail landscape",
                "ancient temple heritage travel street",
                "infinity pool spa resort sunset mountains",
                "campground starry night desert glamping tent",
                "traveler airplane window clouds golden sunrise",
            ],
            "items": [
                ("Amalfi Cliffside Retreat", "Coastal", "$1,490.00", "5 nights boutique villa stay, private boat charter, and vineyard dinner.", "Bestseller"),
                ("Swiss Alpine Chalet Escape", "Mountain", "$1,250.00", "Panoramic wood chalet suites, heated outdoor pool, and glacier passes.", "Popular"),
                ("Maldives Overwater Lagoon", "Luxury", "$2,390.00", "Private ocean deck, reef snorkeling excursion, and sunset seaplane transfer.", "VIP"),
                ("Kyoto Cultural Immersion", "Heritage", "$1,680.00", "Traditional ryokan stay, tea ceremony, bamboo walks, and rail passes.", "Curated"),
                ("Himalayan Sunrise Trek", "Adventure", "$780.00", "Guided ridge trail expedition with boutique eco-lodge stays and meals.", "Adventure"),
                ("Desert Stargazing Glamp", "Unique", "$640.00", "Luxury dome suites, open campfire dinner, and telescope astronomy night.", "Weekend"),
                ("Spa & Forest Sanctuary", "Wellness", "$590.00", "3-day thermal spring retreat, sunrise yoga, and chef organic dining.", "Relax"),
                ("Custom Airport Concierge", "Add-On", "$140.00", "Fast-track lounge access, private chauffeur, and 24/7 WhatsApp concierge.", "Service"),
            ],
            "highlights": [
                ("60+ Destinations", "Hand-vetted boutique stays across 4 continents"),
                ("Free Reschedule", "Flexible date changes up to 7 days before departure"),
                ("24/7 Local Hosts", "Dedicated concierge reachable anytime during travel"),
            ],
            "faqs": [
                ("Can I customize travel dates after booking?", "Yes, add your preferred package and specify dates at checkout—free rescheduling applies up to 7 days out."),
                ("Are airport transfers included?", "Private airport pickup is included in VIP packages and can be added via Airport Concierge."),
                ("Do you offer group discounts?", "Apply WELCOME10 at checkout or contact us for 4+ traveler custom rates."),
            ],
        },
        {
            "domain": "saas",
            "keywords": ["saas", "startup", "software", "tech", "cyber", "cloud", "analytics", "agency", "digital", "automation"],
            "brand_default": "VectorCloud Systems",
            "tagline": "Modern cloud automation, real-time analytics, and developer-first API infrastructure.",
            "accent": "#8b5cf6",
            "accent_dark": "#6d28d9",
            "bg": "#09090f",
            "surface": "#131320",
            "text": "#f5f3ff",
            "muted": "#a6a2c4",
            "page_label": "Solutions",
            "page_file": "menu.html",
            "cta_primary": "Choose Your Plan",
            "cta_secondary": "Request Demo",
            "order_verb": "Select Plan",
            "queries": [
                "futuristic cloud technology workspace glowing glass office",
                "software engineers collaborating glass office laptops",
                "analytics dashboard dark mode charts screen",
                "server room cloud data center blue lights",
                "developer laptop workspace dual monitors",
                "cybersecurity digital shield technology code",
                "ai neural computing abstract light wave",
                "modern startup meeting whiteboard team",
                "clean mobile cloud app screen mockup",
                "fiber optic high speed network technology",
            ],
            "items": [
                ("Workflow Autopilot Pro", "Automation", "$29.00", "No-code webhook builder connecting GitHub, Slack, Stripe, and Postgres.", "Popular"),
                ("Live Observability Suite", "Analytics", "$49.00", "Sub-second logs, flamegraphs, uptime monitors, and instant PagerDuty alerts.", "Core"),
                ("AI Agent Gateway SDK", "AI Tools", "$79.00", "Multi-model router, semantic caching, guardrails, and token cost telemetry.", "New"),
                ("Zero-Trust Secrets Vault", "Security", "$39.00", "Hardware-encrypted env vaults, audit trails, and role-based team keys.", "Secure"),
                ("Global Edge Deployments", "Cloud", "$59.00", "One-click SSR & static edge deployments across 42 global data regions.", "Fast"),
                ("Managed Vector Database", "Database", "$69.00", "Hybrid keyword + semantic search with instant snapshots and backups.", "Scale"),
                ("Team Starter Bundle", "Bundles", "$99.00", "Includes Autopilot + Observability + Vault for growing engineering teams.", "Save 25%"),
                ("Dedicated Architecture Audit", "Advisory", "$249.00", "2-hour deep dive with principal systems engineers to cut latency & cost.", "Expert"),
            ],
            "highlights": [
                ("99.99% Uptime", "Multi-region active-active failover by default"),
                ("< 35ms Latency", "Edge-cached endpoints running close to every user"),
                ("SOC2 Type II", "Enterprise encryption in transit and at rest"),
            ],
            "faqs": [
                ("Can I switch or cancel plans anytime?", "Yes — upgrade, downgrade, or bundle modules from your Order Drawer with zero lock-in."),
                ("Is there a team sandbox for testing?", "Every plan includes unlimited staging environments and local CLI emulation."),
                ("Do you provide SLA guarantees?", "Yes, Pro and Bundle tiers come with a backed 99.99% uptime SLA."),
            ],
        },
        {
            "domain": "gaming",
            "keywords": ["gaming", "game", "esports", "tournament", "streamer", "arcade", "clan", "xbox", "playstation", "valorant"],
            "brand_default": "Vortex Esports Arena",
            "tagline": "Competitive tournaments, 240Hz RTX rigs, creator pods, and pro gaming gear.",
            "accent": "#f43f5e",
            "accent_dark": "#be123c",
            "bg": "#090a10",
            "surface": "#141624",
            "text": "#fff1f2",
            "muted": "#a9adc4",
            "page_label": "Passes",
            "page_file": "menu.html",
            "cta_primary": "Book Passes & Gear",
            "cta_secondary": "Register Squad",
            "order_verb": "Add Pass",
            "queries": [
                "esports gaming arena neon lights gaming pcs",
                "gaming setup rgb mechanical keyboard dual monitor dark",
                "esports players competing stage tournament arena",
                "vr virtual reality headset gamer glowing neon",
                "console gaming controller neon dark desk",
                "creator streaming podcast microphone headset neon",
                "custom mechanical keyboard desk mat gaming",
                "racing simulator cockpit wheel triple monitor",
                "high performance pc case glowing rgb hardware",
                "gaming headset stand neon studio lighting",
            ],
            "items": [
                ("240Hz RTX Bootcamp Pass", "Arena", "$18.00", "2-hour OLED 240Hz RTX 4090 seat with pro peripherals and 10Gbps ping.", "Popular"),
                ("Valorant Champions Entry", "Tournaments", "$25.00", "5v5 verified squad tournament bracket entry for the $5,000 Sunday pool.", "Open"),
                ("Creator Stream Studio", "Studio", "$35.00", "Soundproofed pod with 4K camera, XLR broadcast mic, and dual keylights.", "Creator"),
                ("Sim Racing Cockpit Session", "Racing", "$22.00", "Direct-drive force feedback wheel + triple curved monitors and telemetry.", "Thrill"),
                ("VR Immersion Hour", "VR", "$20.00", "Wireless room-scale VR station loaded with 40+ multiplayer titles.", "Fun"),
                ("1-on-1 Pro Aim Coaching", "Coaching", "$45.00", "Live VOD review, crosshair drills, and tactical team comms coaching.", "Pro"),
                ("Custom Artisan Keycap Set", "Gear", "$55.00", "PBT dye-sublimated backlit keycaps built for crisp tactile acoustics.", "Merch"),
                ("All-Night LAN Party Pass", "Arena", "$38.00", "10 PM to 6 AM unlimited rig access plus cold brew & pizza slice.", "Weekend"),
            ],
            "highlights": [
                ("10Gbps Fiber", "Tournament routing delivering sub-8ms server ping"),
                ("RTX 4090 Rigs", "Calibrated 240Hz OLED displays at every station"),
                ("$10K+ Prizes", "Weekly community brackets with verified payouts"),
            ],
            "faqs": [
                ("How do I book an arena rig or tournament slot?", "Add the desired session pass to your Order Bag and pick your arrival time at checkout."),
                ("Can squads book adjacent PCs?", "Yes, add multiple passes and list your teammate tags in checkout notes."),
                ("Can I bring my own mouse or headset?", "Definitely — every desk includes accessible front-panel USB-C and audio hubs."),
            ],
        },
        {
            "domain": "fitness",
            "keywords": ["gym", "fitness", "yoga", "workout", "trainer", "sports", "crossfit", "pilates"],
            "brand_default": "Apex Forge Athletic",
            "tagline": "Strength conditioning, mobility coaching, and recovery suites built for lasting progress.",
            "accent": "#22c55e",
            "accent_dark": "#15803d",
            "bg": "#0b110e",
            "surface": "#131e18",
            "text": "#f3faf5",
            "muted": "#9cb3a4",
            "page_label": "Programs",
            "page_file": "menu.html",
            "cta_primary": "Join a Program",
            "cta_secondary": "Book Free Trial",
            "order_verb": "Join Plan",
            "queries": [
                "modern athletic fitness gym dark lighting weights",
                "personal trainer coaching athlete barbell workout",
                "dumbbells kettlebells strength rack gym floor",
                "calm sunlit yoga studio stretching session",
                "boxing bag athletic conditioning training gym",
                "indoor rowing cardio machines fitness center",
                "healthy protein smoothie bowl athletic nutrition",
                "sauna cold plunge athletic recovery lounge",
                "group fitness class athletes training together",
                "marathon runner outdoor track sunrise",
            ],
            "items": [
                ("Foundational Strength Club", "Strength", "$69.00", "Unlimited gym floor + coached barbell & kettlebell progressions.", "Popular"),
                ("Metabolic HIIT Pass", "Conditioning", "$59.00", "High-energy 45-minute sled, ski-erg, and core interval workouts.", "Fat Burn"),
                ("Mobility & Vinyasa Yoga", "Yoga", "$49.00", "Guided breathwork, joint decompression, and deep athletic mobility.", "Balance"),
                ("Boxing & Bag Conditioning", "Combat", "$65.00", "Footwork drills, heavy bag rounds, and explosive upper-body stamina.", "Active"),
                ("1-on-1 Personal Coaching", "Personal", "$149.00", "Tailored weekly programming paired with InBody biometric check-ins.", "Pro"),
                ("Recovery Lounge & Cold Plunge", "Recovery", "$39.00", "Infrared sauna, cold plunge contrast pools, and compression boots.", "Wellness"),
                ("Custom Macro Meal Plan", "Nutrition", "$35.00", "High-protein recipes and grocery prep tailored to your training load.", "Add-On"),
                ("Whey & Greens Fuel Pack", "Nutrition", "$45.00", "Grass-fed isolate protein and organic greens blend from our shake bar.", "Fuel"),
            ],
            "highlights": [
                ("Open 5AM–11PM", "Full recovery suites, showers, and biometric tracking"),
                ("Small Groups", "Capped classes so coaches refine your form"),
                ("Zero Contracts", "Flexible monthly plans you manage online anytime"),
            ],
            "faqs": [
                ("Are locker rooms, showers, and towels included?", "Yes — every membership includes luxury towel service, lockers, and recovery access."),
                ("Can beginners join Foundational Strength?", "Absolutely. Every new member receives an onboarding movement screen on Day 1."),
                ("Can I pause or switch plans?", "Yes, manage your active plans directly inside your account dashboard."),
            ],
        },
        {
            "domain": "portfolio",
            "keywords": ["portfolio", "resume", "cv", "personal", "developer", "designer", "freelancer", "photography", "photographer"],
            "brand_default": "Studio Nova Digital",
            "tagline": "Product design, full-stack web engineering, and brand storytelling built for impact.",
            "accent": "#38bdf8",
            "accent_dark": "#0284c7",
            "bg": "#090d16",
            "surface": "#111827",
            "text": "#f1f5f9",
            "muted": "#94a3b8",
            "page_label": "Services",
            "page_file": "menu.html",
            "cta_primary": "Hire / Book Packages",
            "cta_secondary": "Let's Collaborate",
            "order_verb": "Request Scope",
            "queries": [
                "minimalist creative developer desk dual monitors dark",
                "product designer sketching ui ux tablet laptop",
                "modern dark analytics web app ui screen",
                "minimalist mobile fintech app design studio",
                "editorial typography magazine design layout desk",
                "creative photography camera lenses desk setup",
                "modern glass studio architectural workspace",
                "team brainstorming sprint product board studio",
                "clean coding terminal screen dark room",
                "award trophy minimalist creative desk",
            ],
            "items": [
                ("High-Converting Landing Page", "Web Design", "$499.00", "Bespoke responsive layout, custom animations, SEO schema, and fast load.", "Popular"),
                ("Full-Stack Web Application", "Engineering", "$1,499.00", "End-to-end frontend, auth, REST API, database, and cloud deployment.", "Flagship"),
                ("Brand Identity & Logo System", "Branding", "$399.00", "Typography pairing, color palette tokens, SVG logo suite, and brand book.", "Creative"),
                ("UI/UX Design Audit & Redesign", "UI/UX", "$349.00", "Conversion tear-down, Figma prototypes, and component accessibility upgrade.", "Fast"),
                ("E-Commerce Storefront Build", "Commerce", "$999.00", "Complete catalog, cart drawer, checkout workflows, and inventory dashboard.", "Store"),
                ("Interactive Motion Microsite", "Frontend", "$649.00", "Storytelling scroll experiences crafted at 60fps for product launches.", "Signature"),
                ("Performance & SEO Sprint", "Optimization", "$249.00", "Core Web Vitals tuning targeting 98+ Google Lighthouse scores.", "Boost"),
                ("Monthly Retainer Care", "Support", "$199.00", "Continuous updates, analytics tracking, and priority feature requests.", "Care"),
            ],
            "highlights": [
                ("45+ Launches", "Production websites shipped for founders worldwide"),
                ("99 Lighthouse", "Accessible, SEO-ready, mobile-first frontends"),
                ("Transparent Sprints", "Weekly live staging previews & clean source handoff"),
            ],
            "faqs": [
                ("How do I start a project package?", "Select a scope package into your bag and submit your brief at checkout for a same-day kickoff call."),
                ("Do I receive full source code ownership?", "Yes — 100% of code, Figma files, and assets transfer to your repository on launch."),
                ("What is typical turnaround time?", "Landing pages ship in 5 days; full multi-page web apps take 2–3 weeks."),
            ],
        },
        {
            "domain": "salon",
            "keywords": ["salon", "spa", "beauty", "hair", "barber", "skincare", "massage", "nail", "makeup"],
            "brand_default": "Velour Atelier & Spa",
            "tagline": "Modern hair artistry, botanical facials, and serene spa rituals booked online.",
            "accent": "#ec4899",
            "accent_dark": "#be185d",
            "bg": "#140d12",
            "surface": "#21151d",
            "text": "#fdf2f8",
            "muted": "#c9adbd",
            "page_label": "Treatments",
            "page_file": "menu.html",
            "cta_primary": "Book Treatments",
            "cta_secondary": "Visit Sanctuary",
            "order_verb": "Book Service",
            "queries": [
                "luxury modern hair salon mirrors warm lighting",
                "relaxing spa massage wellness stones candles",
                "botanical skincare glass dropper serum spa aesthetic",
                "professional hair styling salon chair studio",
                "minimalist nail manicure beauty studio",
                "aromatherapy eucalyptus spa towel treatment",
                "glowing skin facial spa treatment room",
                "clean barber grooming studio warm leather chair",
                "herbal tea relaxation lounge spa sanctuary",
                "luxury gift box botanical bath salts cosmetic",
            ],
            "items": [
                ("Precision Cut & Silk Blowout", "Hair", "$65.00", "Custom consultation, botanical cleanse, architectural cut, and gloss.", "Popular"),
                ("Botanical Glass-Skin Facial", "Skincare", "$95.00", "Enzymatic exfoliation, LED light therapy, and hyaluronic hydration mask.", "Signature"),
                ("Hot Basalt Stone Massage", "Spa", "$115.00", "75-minute aromatherapy massage dissolving deep shoulder & back tension.", "Relax"),
                ("Dimensional Sunlit Balayage", "Color", "$155.00", "Hand-painted tonal highlights paired with bond-repairing protein glaze.", "Artisan"),
                ("Mineral Gel Manicure", "Nails", "$48.00", "Warm rosewater soak, cuticle precision, and chip-free vegan gel color.", "Clean"),
                ("Classic Beard & Towel Shave", "Grooming", "$42.00", "Hot eucalyptus towel wrap, straight-razor line work, and cedar balm.", "Crisp"),
                ("Bridal & Event Glam Suite", "Events", "$185.00", "Full trial plus camera-ready luminous styling and lashes.", "Bespoke"),
                ("Botanical Home Care Duo", "Retail", "$58.00", "Sulfate-free argan shampoo + vitamin-C barrier serum gift set.", "Take Home"),
            ],
            "highlights": [
                ("Clean Botanicals", "100% cruelty-free vegan hair and skincare formulas"),
                ("Master Stylists", "Editorial-trained artists with 10+ years craft"),
                ("Herbal Tea Lounge", "Complimentary calming infusions with every appointment"),
            ],
            "faqs": [
                ("Can I book multiple treatments in one visit?", "Yes — add Hair, Skincare, or Spa treatments to your Booking Bag to reserve a combined session."),
                ("Do you patch-test hair color & facials?", "Yes, complimentary sensitivity checks are offered before every chemical treatment."),
                ("Are gift bundles available for delivery?", "Yes, our retail sets ship wrapped in gift boxes within 24 hours."),
            ],
        },
        {
            "domain": "automotive",
            "keywords": ["car", "auto", "automotive", "motors", "vehicle", "bike", "ev", "dealership", "garage", "mechanic"],
            "brand_default": "Apex Drive Motors",
            "tagline": "Certified performance vehicles, electric mobility, and transparent online reservations.",
            "accent": "#ef4444",
            "accent_dark": "#b91c1c",
            "bg": "#0b0c10",
            "surface": "#161820",
            "text": "#f8fafc",
            "muted": "#9ca3af",
            "page_label": "Inventory",
            "page_file": "menu.html",
            "cta_primary": "Reserve Vehicles & Care",
            "cta_secondary": "Book Test Drive",
            "order_verb": "Reserve Slot",
            "queries": [
                "sleek modern sports car showroom lighting studio",
                "electric vehicle charging station modern garage",
                "luxury sports car leather steering wheel cockpit",
                "certified auto mechanic diagnostic garage workshop",
                "performance coupe driving mountain highway sunset",
                "modern motorcycle dark moody showroom",
                "luxury suv exterior studio clean concrete",
                "car detailing ceramic coating glossy paint reflection",
                "alloy sports wheel brake caliper closeup",
                "happy customer holding car keys showroom",
            ],
            "items": [
                ("Aether EV GT-Line (Reservation)", "Electric", "$499.00", "Refundable reservation for 340-mile AWD electric grand tourer.", "Featured"),
                ("Apex Sport Coupe S (Test Drive)", "Performance", "$99.00", "Private track & highway test session in 480HP twin-turbo coupe.", "New Arrival"),
                ("Terra Hybrid Family SUV (Tour)", "SUV", "$50.00", "7-seat 42 MPG hybrid inspection and home test-drive delivery.", "Family"),
                ("150-Point Diagnostic Check", "Workshop", "$110.00", "Full battery state-of-health, laser alignment, and ECU report.", "Certified"),
                ("5-Year Ceramic Paint Shield", "Detailing", "$490.00", "Two-stage swirl correction locked under hydrophobic 9H glass coat.", "Protect"),
                ("Express Synthetic Oil & Brakes", "Workshop", "$125.00", "60-minute pit-stop service using OEM synthetic lubricants.", "Fast"),
                ("Home EV Charger Installation", "EV Care", "$650.00", "Certified 11kW smart Level-2 wallbox supply and safe wiring.", "Turnkey"),
                ("Performance Tire & Wheel Balance", "Service", "$180.00", "Road-force balancing and nitrogen fill for razor-sharp handling.", "Grip"),
            ],
            "highlights": [
                ("7-Day Exchange", "Complete peace of mind on every certified vehicle"),
                ("2-Year Warranty", "Powertrain and high-voltage battery protection included"),
                ("Zero Hidden Fees", "Clear itemized pricing before you ever step inside"),
            ],
            "faqs": [
                ("Are vehicle reservation deposits refundable?", "Yes, 100% refundable anytime prior to final purchase paperwork."),
                ("Do you deliver test drives to home or office?", "Select your address in checkout notes for doorstep test-drive scheduling."),
                ("Do you service EVs and hybrids?", "Yes — our workshop holds high-voltage EV safety and battery calibration certification."),
            ],
        },
        {
            "domain": "blog",
            "keywords": ["blog", "news", "magazine", "article", "journal", "media", "editorial", "podcast"],
            "brand_default": "Signal & Craft Journal",
            "tagline": "Independent long-form essays, sharp reporting, and collector print editions.",
            "accent": "#f59e0b",
            "accent_dark": "#b45309",
            "bg": "#0f0f12",
            "surface": "#1a1a20",
            "text": "#fafaf9",
            "muted": "#a8a29e",
            "page_label": "Issues",
            "page_file": "menu.html",
            "cta_primary": "Subscribe & Editions",
            "cta_secondary": "Submit Pitch",
            "order_verb": "Get Edition",
            "queries": [
                "minimalist writer workspace notebook coffee typewriter",
                "modern podcast recording studio condenser microphone",
                "independent print magazine stack cafe table aesthetic",
                "photojournalist camera street photography twilight",
                "reading glasses open hardcover book morning sunlight",
                "creative editorial newsroom team table",
                "vinyl records coffee desk evening warm lamp",
                "architectural city skyline golden hour wide photo",
                "artisan typography printing press studio",
                "minimalist headphones desk notebook workspace",
            ],
            "items": [
                ("Digital All-Access Membership", "Subscriptions", "$9.00", "Ad-free archive access, audio narrations, and weekly Sunday dispatch.", "Popular"),
                ("Collector Print Quarterly #18", "Print", "$24.00", "180-page heavyweight uncoated magazine featuring architectural photo essays.", "Limited"),
                ("Designing Calm Software (Issue)", "Design", "$12.00", "Deep-dive report on typography, speed, and human-centered interfaces.", "Featured"),
                ("Local-First AI Field Guide", "Technology", "$15.00", "Illustrated handbook to running fast open AI models on personal hardware.", "Guide"),
                ("Founder Podcasts Season Box", "Audio", "$18.00", "24 ad-free bonus episodes with full searchable PDF transcripts.", "Audio"),
                ("Annual Print + Digital Pass", "Subscriptions", "$89.00", "Four quarterly print books shipped worldwide plus full digital perks.", "Best Value"),
                ("Minimalist Editorial Tote Bag", "Merch", "$28.00", "12oz organic cotton book bag printed in matte charcoal ink.", "Shop"),
                ("Gift Subscription Card", "Gifts", "$45.00", "6 months of Signal & Craft delivered with your custom message.", "Gift"),
            ],
            "highlights": [
                ("100% Ad-Free", "Reader-supported journalism with zero tracking pixels"),
                ("90K+ Readers", "Weekly digest trusted by engineers, chefs, and founders"),
                ("Print + Audio", "Read online, listen on commutes, or collect print"),
            ],
            "faqs": [
                ("How do digital subscriptions work?", "Create an account or order a membership tier to unlock instant member archive access."),
                ("Do print quarterly magazines ship internationally?", "Yes — tracked worldwide shipping from regional hubs."),
                ("Can readers submit essays or guest pitches?", "Send pitches anytime through our Contact page with 2-paragraph outlines."),
            ],
        },
    ]


_DOMAIN_PROFILES = _build_domain_profiles()

_UNIVERSAL_ACCENTS = [
    ("#0ea5e9", "#0369a1", "#08101c", "#111d30"),
    ("#8b5cf6", "#6d28d9", "#0c0a1a", "#17142e"),
    ("#10b981", "#047857", "#071410", "#0e241d"),
    ("#f97316", "#c2410c", "#140d08", "#22170f"),
    ("#ec4899", "#be185d", "#140910", "#22101c"),
]


def _extract_custom_brand(task: str) -> Optional[str]:
    m = re.search(
        r"\b(?:called|named|brand(?:\s+name)?\s+(?:is\s+)?)\s*([a-zA-Z0-9][a-zA-Z0-9\s&'\-]{1,32})",
        task,
        re.I,
    )
    if m:
        candidate = re.sub(r"\b(?:website|websit|site|web\s*page|folder|page|app)\b.*$", "", m.group(1), flags=re.I).strip()
        if 2 <= len(candidate) <= 32:
            return candidate.title()
    return None


def analyze_website_topic(task: str, folder_name: str = "") -> Dict:
    """Determines rich domain profile, brand title, palette, queries, FAQs, and 8 items for ANY website prompt."""
    clean_task = (task or "modern business").strip()
    lower_task = clean_task.lower()

    matched_profile = None
    best_score = 0
    for prof in _DOMAIN_PROFILES:
        score = sum(
            1 for kw in prof["keywords"]
            if re.search(r"\b" + re.escape(kw) + r"\b", lower_task)
        )
        if score > best_score:
            best_score = score
            matched_profile = prof

    custom_brand = _extract_custom_brand(clean_task)
    if matched_profile:
        brand = custom_brand or matched_profile["brand_default"]
        return {
            **matched_profile,
            "brand": brand,
            "topic_title": clean_task.title(),
        }

    # Dynamic universal profile synthesized from ANY prompt's topic keywords
    stop_tokens = {
        "make", "create", "build", "design", "develop", "write", "fully", "full",
        "professional", "profacational", "profactional", "website", "websit", "webpage",
        "site", "for", "a", "an", "the", "my", "any", "new", "modern", "complete",
        "responsive", "page", "landing", "web", "app", "kind", "of", "and", "with",
        "using", "html", "css", "javascript", "bootstrap", "vs", "code", "vscode",
        "login", "register", "order", "system", "also", "add",
    }
    cleaned_words = [w for w in re.findall(r"[a-zA-Z0-9]+", clean_task) if w.lower() not in stop_tokens]
    topic_label = " ".join(cleaned_words[:4]).title() if cleaned_words else (folder_name.replace("_", " ").title() or "Horizon Studio")
    brand = custom_brand or f"{topic_label} Hub"

    palette_idx = sum(ord(ch) for ch in topic_label) % len(_UNIVERSAL_ACCENTS)
    accent, accent_dark, bg, surface = _UNIVERSAL_ACCENTS[palette_idx]

    return {
        "domain": "general",
        "brand": brand,
        "topic_title": topic_label,
        "tagline": f"Modern {topic_label.lower()} products, verified quality, and seamless online booking & ordering.",
        "accent": accent,
        "accent_dark": accent_dark,
        "bg": bg,
        "surface": surface,
        "text": "#f8fafc",
        "muted": "#9fb0c7",
        "page_label": "Catalog",
        "page_file": "menu.html",
        "cta_primary": f"Explore {topic_label}",
        "cta_secondary": "Connect With Us",
        "order_verb": "Add to Order",
        "queries": [
            f"{topic_label} modern architectural showcase wide",
            f"{topic_label} expert team working studio",
            f"{topic_label} flagship product modern display",
            f"{topic_label} closeup craftsmanship detail",
            f"{topic_label} clean contemporary installation",
            f"{topic_label} technology smart equipment",
            f"{topic_label} custom kit package design",
            f"{topic_label} customer enjoying service",
            f"{topic_label} outdoor scenic aesthetic",
            f"{topic_label} sustainable quality studio",
        ],
        "items": [
            (f"{topic_label} Essential Kit", "Featured", "$89.00", f"All-in-one {topic_label.lower()} starter package built for everyday performance and reliability.", "Bestseller"),
            (f"Pro {topic_label} Suite", "Premium", "$179.00", f"High-capacity {topic_label.lower()} configuration engineered for maximum durability.", "Top Rated"),
            (f"Guided {topic_label} Setup", "Services", "$49.00", f"1-on-1 specialist consultation and tailored installation for your {topic_label.lower()} needs.", "Guided"),
            (f"Express {topic_label} Upgrade", "Services", "$69.00", "24-hour rapid tune-up, optimization, and performance inspection.", "Fast"),
            (f"Compact {topic_label} Edition", "Featured", "$59.00", f"Lightweight, space-saving {topic_label.lower()} build ideal for home or travel.", "Compact"),
            (f"Custom {topic_label} Bundle", "Bundles", "$139.00", f"Combined value pack pairing top {topic_label.lower()} accessories with priority care.", "Save 20%"),
            (f"Annual {topic_label} Care Pass", "Support", "$99.00", "12 months priority support, seasonal checkups, and free part replacements.", "Care"),
            (f"Enterprise {topic_label} Pack", "Bundles", "$299.00", f"Full commercial-grade {topic_label.lower()} rollout backed by dedicated support.", "Pro"),
        ],
        "highlights": [
            ("Built for Speed", f"Tailored specifically around modern {topic_label.lower()} standards"),
            ("Online Ordering", "Instant cart checkout with order tracking inside your account"),
            ("24/7 Support", "Dedicated specialists ready whenever you need assistance"),
        ],
        "faqs": [
            (f"How do I order or book {topic_label.lower()} packages?", "Click Add to Order on any card, open your Order Bag, enter your details or promo WELCOME10, and confirm."),
            ("Can I register an account to save orders?", "Yes! Use the Login / Register button in the top navigation bar across any page."),
            ("Can I customize features later?", "Yes — just tell JARVIS what to add or change on your website anytime."),
        ],
    }


def _is_clean_photo_url(url: str) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    low = url.lower()
    return not any(bad in low for bad in _WATERMARK_OR_BAD_IMAGE_TERMS)


def _validate_image_bytes(raw_bytes: bytes) -> Optional[str]:
    if not raw_bytes or len(raw_bytes) < 4000:
        return None
    if HAS_PIL:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                fmt = (img.format or "").upper()
                w, h = img.size
                if w < 420 or h < 280:
                    return None
                if fmt in {"JPEG", "JPG"}:
                    return "jpg"
                if fmt in {"PNG", "WEBP"}:
                    return "png" if fmt == "PNG" else "webp"
        except Exception:
            return None
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


def _download_validated_image(url: str, dest_base_no_ext: str, slot_key: str = "item", timeout: float = 6.5) -> Optional[str]:
    """Downloads, validates, crops cleanly to optimal web dimensions, and saves optimized JPEG."""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Accept": "image/avif,image/webp,image/apng,image/jpeg,image/png,*/*;q=0.8",
        }
        resp = requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=True)
        if resp.status_code != 200:
            return None
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "text/html" in ctype or "application/json" in ctype:
            return None
        chunks = []
        total = 0
        for chunk in resp.iter_content(chunk_size=16384):
            if chunk:
                chunks.append(chunk)
                total += len(chunk)
                if total > 2 * 1024 * 1024:
                    break
        raw = b"".join(chunks)
        ext = _validate_image_bytes(raw)
        if not ext:
            return None
        if HAS_PIL:
            with Image.open(io.BytesIO(raw)) as img:
                rgb = img.convert("RGB")
                target_size = (1280, 720) if slot_key in {"hero", "about", "gallery_1"} else (800, 600)
                fitted = ImageOps.fit(rgb, target_size, method=Image.Resampling.LANCZOS)
                out_path = f"{dest_base_no_ext}.jpg"
                fitted.save(out_path, format="JPEG", quality=85, optimize=True, progressive=True)
                return out_path
        out_path = f"{dest_base_no_ext}.{ext}"
        with open(out_path, "wb") as f:
            f.write(raw)
        return out_path
    except Exception:
        return None


def _search_pexels_or_unsplash(query: str, limit: int = 3) -> List[str]:
    """Queries optional Pexels or Unsplash API keys if configured in environment."""
    urls: List[str] = []
    pexels_key = (os.environ.get("PEXELS_API_KEY") or "").strip()
    if pexels_key:
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "per_page": limit, "orientation": "landscape"},
                headers={"Authorization": pexels_key},
                timeout=4.0,
            )
            if r.status_code == 200:
                for ph in r.json().get("photos", []):
                    src = (ph.get("src") or {}).get("large") or (ph.get("src") or {}).get("landscape")
                    if src and _is_clean_photo_url(src):
                        urls.append(src)
        except Exception:
            pass

    unsplash_key = (os.environ.get("UNSPLASH_ACCESS_KEY") or "").strip()
    if unsplash_key and not urls:
        try:
            r = requests.get(
                "https://api.unsplash.com/search/photos",
                params={"query": query, "per_page": limit, "orientation": "landscape"},
                headers={"Authorization": f"Client-ID {unsplash_key}"},
                timeout=4.0,
            )
            if r.status_code == 200:
                for res in r.json().get("results", []):
                    u = (res.get("urls") or {}).get("regular")
                    if u and _is_clean_photo_url(u):
                        urls.append(u)
        except Exception:
            pass
    return urls


_DDG_LOCK = threading.Lock()


def _short_photo_terms(query: str, max_words: int = 3) -> str:
    """Extracts crisp 2-3 visual nouns from a long query so stock/Wikimedia searches hit real photos."""
    stop = {
        "the", "and", "for", "with", "high", "quality", "photography", "photo",
        "modern", "upscale", "warm", "lighting", "clean", "aesthetic", "scenic",
        "cozy", "artisan", "fresh", "classic", "signature", "custom", "pro",
        "edition", "pass", "bundle", "pack", "suite", "session", "service",
        "curated", "escape", "retreat", "immersion", "experience", "editorial",
    }
    words = [w for w in re.findall(r"[a-zA-Z]+", (query or "").lower()) if len(w) > 2 and w not in stop]
    if not words:
        words = re.findall(r"[a-zA-Z]+", (query or "travel").lower())[:max_words]
    dedup = list(dict.fromkeys(words))
    return " ".join(dedup[:max_words]) or "modern architecture"


def _search_wikimedia_urls(query: str, limit: int = 5) -> List[str]:
    try:
        short_q = _short_photo_terms(query, max_words=3)
        params = {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": f"{short_q} filetype:bitmap",
            "gsrlimit": str(limit),
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "iiurlwidth": "1200",
            "format": "json",
        }
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params=params,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JARVISWeb/1.0"},
            timeout=5.0,
        )
        if resp.status_code != 200:
            return []
        pages = (resp.json().get("query") or {}).get("pages") or {}
        urls: List[str] = []
        for p in pages.values():
            infos = p.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = (info.get("mime") or "").lower()
            w = info.get("width", 0) or 0
            h = info.get("height", 0) or 0
            if mime not in {"image/jpeg", "image/png", "image/webp"} or w < 600 or h < 400:
                continue
            u = info.get("thumburl") or info.get("url")
            if u and _is_clean_photo_url(u):
                urls.append(u)
        return urls
    except Exception:
        return []


def _search_ddg_image_urls(query: str, limit: int = 5) -> List[str]:
    try:
        short_q = _short_photo_terms(query, max_words=4)
        with _DDG_LOCK:
            time.sleep(0.18)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    from ddgs import DDGS
                except ImportError:
                    from duckduckgo_search import DDGS
                with DDGS() as ddgs:
                    results = list(ddgs.images(short_q, max_results=limit))
        urls = [
            r["image"] for r in results
            if isinstance(r, dict) and r.get("image") and _is_clean_photo_url(r["image"])
        ]
        editorial = [u for u in urls if any(h in u.lower() for h in ("unsplash.com", "pexels.com", "pixabay.com", "wikimedia.org"))]
        others = [u for u in urls if u not in editorial]
        return editorial + others
    except Exception:
        return []


def _search_bing_image_urls(query: str, limit: int = 6) -> List[str]:
    """Fetches real high-resolution photograph URLs from Bing Images HTML search (zero API key)."""
    try:
        short_q = _short_photo_terms(query, max_words=4)
        url = f"https://www.bing.com/images/search?q={urllib.parse.quote(short_q)}&qft=+filterui:photo-photo"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        }
        resp = requests.get(url, headers=headers, timeout=5.0)
        if resp.status_code != 200:
            return []
        raw_matches = re.findall(r'murl&quot;:&quot;(https?://[^&]+?)&quot;', resp.text)
        if not raw_matches:
            raw_matches = re.findall(r'"murl":"(https?://[^"]+?)"', resp.text)
        clean = [u.replace("\\/", "/") for u in raw_matches if _is_clean_photo_url(u.replace("\\/", "/"))]
        return clean[:limit]
    except Exception:
        return []


def _search_wikipedia_pageimages(query: str, limit: int = 4) -> List[str]:
    """Queries Wikipedia PageImages API for clean encyclopedic real photographs matching the subject."""
    try:
        short_q = _short_photo_terms(query, max_words=4)
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": short_q,
            "gsrlimit": str(limit),
            "prop": "pageimages",
            "piprop": "thumbnail|original",
            "pithumbsize": "1000",
            "format": "json",
        }
        resp = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params=params,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JARVISWeb/1.0"},
            timeout=5.0,
        )
        if resp.status_code != 200:
            return []
        pages = (resp.json().get("query") or {}).get("pages") or {}
        urls: List[str] = []
        for p in pages.values():
            thumb = (p.get("thumbnail") or {}).get("source") or (p.get("original") or {}).get("source")
            if thumb and _is_clean_photo_url(thumb) and not thumb.lower().endswith(".svg"):
                urls.append(thumb)
        return urls
    except Exception:
        return []


def _get_loremflickr_url(query: str, idx: int, slot_key: str) -> str:
    """Returns a real Creative Commons Flickr photo URL matching 2-3 short topic tags."""
    tags = ",".join(_short_photo_terms(query, max_words=3).split()[:3])
    w, h = (1280, 720) if slot_key in {"hero", "about", "gallery_1"} else (800, 600)
    return f"https://loremflickr.com/{w}/{h}/{urllib.parse.quote(tags)}?lock={idx + 17}"


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 6:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (30, 41, 59)


def _generate_local_themed_image(dest_base_no_ext: str, slot_key: str, profile: Dict, idx: int, label_override: str = "") -> str:
    """Renders an optimized progressive JPEG visual using Pillow when offline/unreachable."""
    out_path = f"{dest_base_no_ext}.jpg"
    if not HAS_PIL:
        svg_path = f"{dest_base_no_ext}.svg"
        accent = profile.get("accent", "#e07a22")
        bg = profile.get("bg", "#0e1015")
        title = html.escape(label_override or profile.get("brand", "JARVIS Studio"))
        with open(svg_path, "w", encoding="utf-8") as f:
            f.write(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600">'
                f'<rect width="800" height="600" fill="{bg}"/>'
                f'<circle cx="620" cy="180" r="160" fill="{accent}" fill-opacity="0.28"/>'
                f'<text x="60" y="310" fill="#ffffff" font-family="sans-serif" font-size="40" font-weight="700">{title}</text>'
                f'</svg>'
            )
        return svg_path

    w, h = (1280, 720) if slot_key in {"hero", "about", "gallery_1"} else (800, 600)
    bg_rgb = _hex_to_rgb(profile.get("bg", "#0e1015"))
    surf_rgb = _hex_to_rgb(profile.get("surface", "#171a22"))
    acc_rgb = _hex_to_rgb(profile.get("accent", "#e07a22"))

    img = Image.new("RGB", (w, h), bg_rgb)
    draw = ImageDraw.Draw(img, "RGBA")

    for y_pos in range(0, h, 4):
        ratio = y_pos / h
        r = int(bg_rgb[0] * (1 - ratio) + surf_rgb[0] * ratio)
        g = int(bg_rgb[1] * (1 - ratio) + surf_rgb[1] * ratio)
        b = int(bg_rgb[2] * (1 - ratio) + surf_rgb[2] * ratio)
        draw.rectangle([0, y_pos, w, y_pos + 4], fill=(r, g, b, 255))

    cx = int(w * 0.72) - ((idx * 45) % int(w * 0.28))
    cy = int(h * 0.42) + ((idx * 35) % int(h * 0.22))
    rad = int(min(w, h) * 0.34)
    draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(*acc_rgb, 60))
    draw.ellipse([cx - int(rad * 0.65), cy - int(rad * 0.65), cx + int(rad * 0.65), cy + int(rad * 0.65)], fill=(*acc_rgb, 95))

    card_x2 = int(w * 0.62)
    draw.rounded_rectangle([55, 65, card_x2, h - 65], radius=28, fill=(255, 255, 255, 16), outline=(*acc_rgb, 145), width=3)

    try:
        title_font = ImageFont.truetype("segoeui.ttf", 40 if w >= 1200 else 32)
        sub_font = ImageFont.truetype("segoeui.ttf", 22 if w >= 1200 else 19)
        badge_font = ImageFont.truetype("segoeuib.ttf", 17)
    except Exception:
        title_font = sub_font = badge_font = ImageFont.load_default()

    item_idx = max(0, idx - 2)
    items = profile.get("items", [])
    if label_override:
        main_title = label_override
        sub_line = profile.get("brand", "")
    elif slot_key.startswith("item_") and item_idx < len(items):
        main_title = items[item_idx][0]
        sub_line = f"{items[item_idx][1]} • {items[item_idx][2]}"
    else:
        main_title = profile.get("brand", "Studio")
        queries = profile.get("queries", [main_title])
        sub_line = " ".join(queries[idx % len(queries)].split()[:6]).title()

    badge_txt = slot_key.replace("_", " ").upper()
    draw.rounded_rectangle([85, 105, 255, 142], radius=16, fill=(*acc_rgb, 230))
    draw.text((104, 113), badge_txt, fill=(255, 255, 255, 255), font=badge_font)
    draw.text((85, int(h * 0.36)), main_title[:32], fill=(255, 255, 255, 255), font=title_font)
    draw.text((85, int(h * 0.50)), sub_line[:44], fill=(225, 232, 240, 220), font=sub_font)
    draw.text((85, h - 108), f"{profile.get('brand', 'JARVIS Studio')} • Optimized Visual", fill=(200, 210, 222, 165), font=badge_font)

    img.save(out_path, format="JPEG", quality=85, optimize=True, progressive=True)
    return out_path


def _collect_single_slot(slot_key: str, query: str, images_dir: str, profile: Dict, idx: int, label_override: str = "") -> Tuple[str, str, str]:
    dest_base = os.path.join(images_dir, slot_key)
    for ext in ("jpg", "jpeg", "png", "webp", "svg"):
        existing = f"{dest_base}.{ext}"
        if os.path.exists(existing) and os.path.getsize(existing) > 500:
            return slot_key, f"assets/images/{slot_key}.{ext}", "existing"

    candidate_urls: List[str] = _search_pexels_or_unsplash(query, limit=3)
    if len(candidate_urls) < 2:
        candidate_urls.extend(_search_bing_image_urls(query, limit=6))
    if len(candidate_urls) < 2:
        candidate_urls.extend(_search_wikipedia_pageimages(query, limit=4))
    if len(candidate_urls) < 2:
        candidate_urls.extend(_search_wikimedia_urls(query, limit=5))
    if len(candidate_urls) < 2:
        candidate_urls.extend(_search_ddg_image_urls(query, limit=5))

    for url in candidate_urls[:10]:
        if not _is_clean_photo_url(url):
            continue
        saved = _download_validated_image(url, dest_base, slot_key=slot_key, timeout=5.5)
        if saved:
            return slot_key, f"assets/images/{os.path.basename(saved)}", "stock_photo"

    # Real Creative Commons Flickr photography fallback matching short topic tags
    flickr_url = _get_loremflickr_url(query, idx, slot_key)
    saved = _download_validated_image(flickr_url, dest_base, slot_key=slot_key, timeout=7.5)
    if saved:
        return slot_key, f"assets/images/{os.path.basename(saved)}", "flickr_photo"

    # Broad photographic domain retry (NEVER includes words like 'menu' or 'catalog')
    domain_broad = _DOMAIN_BROAD_PHOTO_HINTS.get(
        profile.get("domain", "general"),
        _short_photo_terms(profile.get("topic_title", "architecture"), 2),
    )
    broad_bing = _search_bing_image_urls(domain_broad, limit=8)
    broad_wp = _search_wikipedia_pageimages(domain_broad, limit=6)
    broad_candidates = (
        (broad_bing[idx % max(1, len(broad_bing)):] + broad_bing)
        + (broad_wp[idx % max(1, len(broad_wp)):] + broad_wp)
        + [_get_loremflickr_url(domain_broad, idx + 31, slot_key)]
    )
    for url in broad_candidates:
        if not _is_clean_photo_url(url):
            continue
        saved = _download_validated_image(url, dest_base, slot_key=slot_key, timeout=6.5)
        if saved:
            return slot_key, f"assets/images/{os.path.basename(saved)}", "stock_photo"

    encoded_q = urllib.parse.quote(f"{_short_photo_terms(query, 4)}, photorealistic, crisp editorial photography, no text")
    pollinations_url = f"https://image.pollinations.ai/prompt/{encoded_q}?width=960&height=640&nologo=true&seed={idx + 23}"
    saved = _download_validated_image(pollinations_url, dest_base, slot_key=slot_key, timeout=14.0)
    if saved:
        return slot_key, f"assets/images/{os.path.basename(saved)}", "ai_image"

    saved = _generate_local_themed_image(dest_base, slot_key, profile, idx, label_override=label_override)
    return slot_key, f"assets/images/{os.path.basename(saved)}", "local_artwork"


def _build_slot_query(slot_key: str, idx: int, task: str, profile: Dict) -> str:
    """Builds a crisp photography search query aligned directly to each item/banner slot."""
    queries = profile.get("queries", [])
    items = profile.get("items", [])
    domain = profile.get("domain", "general")
    if slot_key.startswith("item_"):
        item_num = int(slot_key.split("_")[1]) - 1
        if 0 <= item_num < len(items):
            item_title = items[item_num][0]
            item_cat = items[item_num][1] if len(items[item_num]) > 1 else domain
            raw_words = [
                w for w in re.findall(r"[a-zA-Z0-9]+", item_title.lower())
                if w not in {"menu", "template", "flyer", "poster", "brochure", "the", "a", "an", "and", "of", "with"}
            ]
            if len(raw_words) <= 4:
                item_terms = " ".join(raw_words)
            else:
                # Preserve opening qualifiers and trailing head noun (e.g. "Dark Choco Sea Salt Cookie" -> "dark choco cookie")
                item_terms = f"{raw_words[0]} {raw_words[1]} {raw_words[-1]}"
            words = item_terms.split()
            if len(words) < 2:
                cat_word = _short_photo_terms(item_cat, max_words=1)
                if cat_word and cat_word not in words:
                    item_terms = f"{item_terms} {cat_word}".strip()
            return item_terms or _DOMAIN_BROAD_PHOTO_HINTS.get(domain, domain)
    if slot_key == "gallery_1":
        return queries[-1] if queries else f"{task} interior"
    return queries[idx] if idx < len(queries) else f"{task} {slot_key}"


def collect_website_images(task: str, folder_path: str, profile: Optional[Dict] = None) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Collects and optimizes 11 1-to-1 topic-suitable images into `<folder_path>/assets/images/`."""
    profile = profile or analyze_website_topic(task, os.path.basename(folder_path))
    images_dir = os.path.join(folder_path, "assets", "images")
    os.makedirs(images_dir, exist_ok=True)

    slots: Dict[str, str] = {}
    sources: Dict[str, str] = {}

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {
            pool.submit(
                _collect_single_slot,
                slot_key,
                _build_slot_query(slot_key, idx, task, profile),
                images_dir,
                profile,
                idx,
            ): slot_key
            for idx, slot_key in enumerate(IMAGE_SLOT_KEYS)
        }
        for fut in as_completed(futures):
            slot_key, rel_path, src_kind = fut.result()
            slots[slot_key] = rel_path
            sources[slot_key] = src_kind

    return slots, sources


def _is_professional_web_output(files_map: Dict[str, str]) -> bool:
    """Strictly validates multi-page Bootstrap website completeness, clean HTML, and zero JSON/placeholder artifacts."""
    if not files_map or "index.html" not in files_map:
        return False

    html_files = {k: v for k, v in files_map.items() if k.lower().endswith(".html")}
    css_files = {k: v for k, v in files_map.items() if k.lower().endswith(".css")}
    js_files = {k: v for k, v in files_map.items() if k.lower().endswith(".js")}
    subpages = [k for k in html_files if k.lower().startswith("pages/")]

    # Must be a true arranged multi-page build with separate CSS & JS files
    if len(subpages) < 2 or not css_files or not js_files:
        return False

    index_html = html_files.get("index.html", "")
    if len(index_html) < 3500 or sum(len(v) for v in css_files.values()) < 500 or sum(len(v) for v in js_files.values()) < 300:
        return False

    # Reject truncated JSON dumps, double-escaped strings, or generic lazy AI placeholders
    bad_markers = (
        "```json", '"index.html":', "schoolname", "brandname", "companyname",
        "since 20xx", "lorem ipsum", "your logo", "example studio"
    )
    for fname, body in html_files.items():
        low = body.lower()
        if "</html>" not in low or "<nav" not in low or "<footer" not in low:
            return False
        if body.count("\\n") > 10 or any(m in low for m in bad_markers):
            return False

    section_count = len(re.findall(r"<(?:section|header|footer|nav)\b", index_html, re.I))
    return section_count >= 4


def enrich_profile_with_ai(
    task: str,
    profile: Dict,
    ai_json_fn: Optional[Callable[[str, str], Optional[str]]] = None,
) -> Dict:
    """
    Uses AI (compact ~900-token JSON call, immune to multi-file truncation) to populate fresh
    domain-specific brand name, tagline, 8 real catalog items, highlights, and FAQs when online.
    """
    if ai_json_fn is None or profile.get("domain") != "general":
        return profile
    sys_p = (
        "You are a brand strategist and content writer. Return ONLY valid JSON with keys: "
        '"brand" (string), "tagline" (string), "page_label" (1 word like Menu/Courses/Services/Catalog), '
        '"items" (array of 8 arrays: [title, category, price_str, short_description, badge, image_search_query]), '
        '"highlights" (array of 3 arrays: [short_stat, description]), '
        '"faqs" (array of 3 arrays: [question, answer]). '
        "NEVER use generic placeholders like BrandName, SchoolName, or 20xx."
    )
    usr_p = f"Create authentic website content for topic: {task}"
    try:
        raw = ai_json_fn(sys_p, usr_p)
        if not raw:
            return profile
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m:
            return profile
        data = json.loads(m.group(0))
        brand = (data.get("brand") or "").strip()
        tagline = (data.get("tagline") or "").strip()
        raw_items = data.get("items") or []
        if not brand or any(p in brand.lower() for p in ("brandname", "schoolname", "companyname", "example")):
            return profile
        parsed_items = []
        custom_queries = list(profile.get("queries", []))
        for idx, it in enumerate(raw_items[:8]):
            if isinstance(it, (list, tuple)) and len(it) >= 5:
                title = str(it[0]).strip()
                cat = str(it[1]).strip()
                price = str(it[2]).strip()
                desc = str(it[3]).strip()
                badge = str(it[4]).strip()
                q_img = str(it[5]).strip() if len(it) > 5 else f"{title} photography"
                if title and desc:
                    parsed_items.append((title, cat, price, desc, badge))
                    if 2 + idx < len(custom_queries):
                        custom_queries[2 + idx] = q_img
        if len(parsed_items) >= 6:
            enriched = {**profile, "brand": brand, "items": parsed_items, "queries": custom_queries}
            if tagline:
                enriched["tagline"] = tagline
            if data.get("page_label"):
                enriched["page_label"] = str(data["page_label"]).strip()[:18]
            if isinstance(data.get("highlights"), list) and len(data["highlights"]) == 3:
                enriched["highlights"] = [(str(h[0]), str(h[1])) for h in data["highlights"] if len(h) >= 2] or enriched["highlights"]
            if isinstance(data.get("faqs"), list) and len(data["faqs"]) >= 2:
                enriched["faqs"] = [(str(q[0]), str(q[1])) for q in data["faqs"] if len(q) >= 2] or enriched["faqs"]
            return enriched
    except Exception:
        pass
    return profile


def normalize_web_files_layout(
    files_map: Dict[str, str],
    image_rel_paths: Dict[str, str],
) -> Dict[str, str]:
    """Arranges web files cleanly (`assets/css/`, `assets/js/`, `pages/`) and fixes asset references."""
    arranged: Dict[str, str] = {}
    rename_map: Dict[str, str] = {}

    for raw_name, content in files_map.items():
        clean = raw_name.replace("\\", "/").lstrip("/")
        base = os.path.basename(clean)
        ext = os.path.splitext(base)[1].lower()

        if clean == "index.html" or base == "index.html":
            target = "index.html"
        elif ext == ".css":
            target = clean if clean.startswith("assets/css/") else f"assets/css/{base}"
        elif ext == ".js":
            target = clean if clean.startswith("assets/js/") else f"assets/js/{base}"
        elif ext == ".html":
            target = clean if clean.startswith("pages/") else f"pages/{base}"
        else:
            target = clean

        rename_map[clean] = target
        rename_map[base] = target
        arranged[target] = content

    hero_img = image_rel_paths.get("hero", "assets/images/hero.jpg")
    gallery_imgs = [
        image_rel_paths.get(k, hero_img)
        for k in ["item_1", "item_2", "item_3", "item_4", "item_5", "item_6", "item_7", "item_8", "about", "gallery_1"]
    ]

    for target_path, content in list(arranged.items()):
        if not target_path.lower().endswith(".html"):
            continue
        is_subpage = target_path.startswith("pages/")
        prefix = "../" if is_subpage else ""

        for old_ref, new_ref in rename_map.items():
            if old_ref == new_ref:
                continue
            resolved_ref = (
                os.path.basename(new_ref)
                if (is_subpage and new_ref.startswith("pages/"))
                else f"{prefix}{new_ref}"
            )
            content = re.sub(
                rf"""((?:href|src)\s*=\s*["'])(?:\./)?{re.escape(old_ref)}(["'])""",
                rf"\1{resolved_ref}\2",
                content,
                flags=re.I,
            )

        img_counter = 0

        def _replace_img(match):
            nonlocal img_counter
            attr, src_val, quote = match.group(1), match.group(2), match.group(3)
            if src_val.startswith("assets/images/") or src_val.startswith("../assets/images/"):
                return match.group(0)
            if "placeholder" in src_val.lower() or "example.com" in src_val.lower() or not src_val.startswith("http"):
                chosen = gallery_imgs[img_counter % len(gallery_imgs)]
                img_counter += 1
                return f"{attr}{prefix}{chosen}{quote}"
            return match.group(0)

        content = re.sub(r"""(<img\b[^>]*?\bsrc\s*=\s*["'])([^"']*)(["'])""", _replace_img, content, flags=re.I)
        arranged[target_path] = content

    return arranged


# ===================== SHARED UNIFIED PAGE COMPONENTS (IDENTICAL ACROSS ALL PAGES) =====================

def _render_head(page_title: str, brand: str, prefix: str = "") -> str:
    return f"""<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(page_title)} — {html.escape(brand)}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css" rel="stylesheet">
  <link rel="stylesheet" href="{prefix}assets/css/style.css">
</head>"""


def _render_navbar(brand: str, page_label: str, page_file: str, active: str, prefix: str = "") -> str:
    """Identical responsive Bootstrap 5 Navbar used across Home, Menu/Catalog, About, Contact, and Login pages."""
    p_home = f"{prefix}index.html"
    p_cat = f"{prefix}pages/{page_file}" if not prefix else page_file
    p_about = f"{prefix}pages/about.html" if not prefix else "about.html"
    p_contact = f"{prefix}pages/contact.html" if not prefix else "contact.html"
    p_login = f"{prefix}pages/login.html" if not prefix else "login.html"

    def _cls(name: str) -> str:
        return "nav-link active fw-semibold" if active == name else "nav-link"

    return f"""  <nav class="navbar navbar-expand-lg sticky-top jarvis-navbar">
    <div class="container py-1">
      <a class="navbar-brand d-flex align-items-center gap-2 fw-bold" href="{p_home}">
        <span class="brand-dot"></span>
        <span data-brand-text>{html.escape(brand)}</span>
      </a>
      <button class="navbar-toggler border-0 shadow-none" type="button" data-bs-toggle="collapse" data-bs-target="#mainNav" aria-label="Toggle navigation">
        <i class="bi bi-list fs-2 text-light-emphasis"></i>
      </button>
      <div class="collapse navbar-collapse" id="mainNav">
        <ul class="navbar-nav mx-auto mb-2 mb-lg-0 gap-lg-2">
          <li class="nav-item"><a class="{_cls('home')}" href="{p_home}">Home</a></li>
          <li class="nav-item"><a class="{_cls('catalog')}" href="{p_cat}">{html.escape(page_label)}</a></li>
          <li class="nav-item"><a class="{_cls('about')}" href="{p_about}">About Us</a></li>
          <li class="nav-item"><a class="{_cls('contact')}" href="{p_contact}">Contact</a></li>
          <li class="nav-item"><a class="{_cls('login')}" href="{p_login}">Account</a></li>
        </ul>
        <div class="d-flex flex-wrap align-items-center gap-2">
          <button class="btn btn-sm btn-outline-accent rounded-pill px-3" type="button" data-bs-toggle="offcanvas" data-bs-target="#orderOffcanvas">
            <i class="bi bi-bag-check me-1"></i>Order (<span class="cart-count">0</span>)
          </button>
          <button class="btn btn-sm btn-accent rounded-pill px-3 nav-auth-trigger" type="button" data-bs-toggle="modal" data-bs-target="#authModal">
            <i class="bi bi-person-circle me-1"></i><span class="nav-auth-label">Login / Register</span>
          </button>
          <button class="btn btn-sm btn-surface rounded-pill px-3 theme-toggle-btn" type="button" title="Switch Theme">
            <i class="bi bi-brightness-high"></i>
          </button>
        </div>
      </div>
    </div>
  </nav>"""


def _render_footer(brand: str, tagline: str, page_label: str, page_file: str, domain_email: str, prefix: str = "") -> str:
    """Identical responsive Bootstrap 5 Mega Footer used across EVERY page."""
    p_home = f"{prefix}index.html"
    p_cat = f"{prefix}pages/{page_file}" if not prefix else page_file
    p_about = f"{prefix}pages/about.html" if not prefix else "about.html"
    p_contact = f"{prefix}pages/contact.html" if not prefix else "contact.html"
    p_login = f"{prefix}pages/login.html" if not prefix else "login.html"

    return f"""  <footer class="jarvis-footer pt-5 pb-4 mt-5">
    <div class="container">
      <div class="row g-4 pb-4 border-bottom border-secondary border-opacity-25">
        <div class="col-lg-4 col-md-6">
          <a class="navbar-brand d-flex align-items-center gap-2 fw-bold mb-3" href="{p_home}">
            <span class="brand-dot"></span><span data-brand-text>{html.escape(brand)}</span>
          </a>
          <p class="text-muted-custom small mb-3">{html.escape(tagline)}</p>
          <div class="d-flex gap-2">
            <a href="{p_contact}" class="social-pill" aria-label="Instagram"><i class="bi bi-instagram"></i></a>
            <a href="{p_contact}" class="social-pill" aria-label="Facebook"><i class="bi bi-facebook"></i></a>
            <a href="{p_contact}" class="social-pill" aria-label="Twitter"><i class="bi bi-twitter-x"></i></a>
            <a href="{p_contact}" class="social-pill" aria-label="YouTube"><i class="bi bi-youtube"></i></a>
          </div>
        </div>
        <div class="col-lg-2 col-md-6">
          <h6 class="fw-bold mb-3">Quick Links</h6>
          <ul class="list-unstyled d-grid gap-2 small">
            <li><a href="{p_home}" class="footer-link">Home</a></li>
            <li><a href="{p_cat}" class="footer-link">{html.escape(page_label)}</a></li>
            <li><a href="{p_about}" class="footer-link">About Us</a></li>
            <li><a href="{p_contact}" class="footer-link">Contact</a></li>
            <li><a href="{p_login}" class="footer-link">Login / Register</a></li>
          </ul>
        </div>
        <div class="col-lg-3 col-md-6">
          <h6 class="fw-bold mb-3">Visit &amp; Support</h6>
          <ul class="list-unstyled d-grid gap-2 small text-muted-custom">
            <li><i class="bi bi-geo-alt text-accent me-2"></i><span data-contact-address>42 Parkside Avenue, Central District</span></li>
            <li><i class="bi bi-telephone text-accent me-2"></i><span data-contact-phone>+1 (555) 234-8910</span></li>
            <li><i class="bi bi-envelope text-accent me-2"></i><span data-contact-email>{html.escape(domain_email)}</span></li>
            <li><i class="bi bi-clock text-accent me-2"></i>Mon–Sun: 7:00 AM – 10:30 PM</li>
          </ul>
        </div>
        <div class="col-lg-3 col-md-6">
          <h6 class="fw-bold mb-3">Weekly Updates</h6>
          <p class="small text-muted-custom mb-2">Get member offers, promo code <strong>WELCOME10</strong>, and fresh arrivals.</p>
          <form class="newsletter-form d-flex gap-2">
            <input type="email" class="form-control form-control-sm custom-input" placeholder="Your email" required>
            <button class="btn btn-sm btn-accent px-3" type="submit">Join</button>
          </form>
        </div>
      </div>
      <div class="d-flex flex-wrap justify-content-between align-items-center pt-3 small text-muted-custom gap-2">
        <span>&copy; 2026 <span data-brand-text>{html.escape(brand)}</span>. All rights reserved.</span>
        <span>Built with Bootstrap 5 &amp; Responsive Web Architecture</span>
      </div>
    </div>
  </footer>"""


def _render_shared_overlays(brand: str, prefix: str = "") -> str:
    """Shared Bootstrap Offcanvas Online Order / Checkout Drawer + Login/Register/Orders Modal + Toast."""
    return f"""  <!-- Online Order & Checkout Offcanvas Drawer -->
  <div class="offcanvas offcanvas-end jarvis-offcanvas" tabindex="-1" id="orderOffcanvas" aria-labelledby="orderOffcanvasLabel">
    <div class="offcanvas-header border-bottom border-secondary border-opacity-25">
      <h5 class="offcanvas-title fw-bold" id="orderOffcanvasLabel"><i class="bi bi-bag-check me-2 text-accent"></i>Online Order Bag</h5>
      <button type="button" class="btn-close btn-close-white" data-bs-dismiss="offcanvas" aria-label="Close"></button>
    </div>
    <div class="offcanvas-body d-flex flex-column">
      <div id="cartItemsContainer" class="flex-grow-1 overflow-auto pe-1 mb-3"></div>
      <div class="border-top border-secondary border-opacity-25 pt-3">
        <div class="input-group input-group-sm mb-2">
          <input type="text" id="promoInput" class="form-control custom-input" placeholder="Promo code (try WELCOME10)">
          <button class="btn btn-outline-accent" type="button" id="applyPromoBtn">Apply</button>
        </div>
        <div class="small d-grid gap-1 mb-3">
          <div class="d-flex justify-content-between text-muted-custom"><span>Subtotal</span><span id="cartSubtotal">$0.00</span></div>
          <div class="d-flex justify-content-between text-muted-custom"><span>Discount</span><span id="cartDiscount">-$0.00</span></div>
          <div class="d-flex justify-content-between fw-bold fs-6 pt-1 border-top border-secondary border-opacity-25"><span>Total</span><span id="cartTotal">$0.00</span></div>
        </div>
        <form id="checkoutForm" class="d-grid gap-2">
          <input type="text" id="orderName" class="form-control form-control-sm custom-input" placeholder="Full Name" required>
          <input type="text" id="orderAddress" class="form-control form-control-sm custom-input" placeholder="Delivery Address or Table / Note" required>
          <select id="orderPayment" class="form-select form-select-sm custom-input">
            <option value="Online UPI / Card">Online UPI / Card</option>
            <option value="Cash on Delivery">Cash on Delivery</option>
            <option value="Pay at Counter">Express Pickup / Counter</option>
          </select>
          <div class="d-flex gap-2 mt-1">
            <button type="button" class="btn btn-sm btn-surface w-50" id="clearCartBtn">Clear</button>
            <button type="submit" class="btn btn-sm btn-accent w-100 fw-semibold">Place Order</button>
          </div>
        </form>
      </div>
    </div>
  </div>

  <!-- Login / Register / Order History Modal -->
  <div class="modal fade" id="authModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered">
      <div class="modal-content jarvis-modal">
        <div class="modal-header border-bottom border-secondary border-opacity-25">
          <h5 class="modal-title fw-bold"><i class="bi bi-shield-lock me-2 text-accent"></i><span data-brand-text>{html.escape(brand)}</span> Account</h5>
          <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal" aria-label="Close"></button>
        </div>
        <div class="modal-body">
          <ul class="nav nav-pills nav-fill mb-3 gap-2" id="authTabs" role="tablist">
            <li class="nav-item"><button class="nav-link active" data-bs-toggle="pill" data-bs-target="#tabLogin" type="button">Login</button></li>
            <li class="nav-item"><button class="nav-link" data-bs-toggle="pill" data-bs-target="#tabRegister" type="button">Register</button></li>
            <li class="nav-item"><button class="nav-link" data-bs-toggle="pill" data-bs-target="#tabOrders" type="button">My Orders</button></li>
          </ul>
          <div class="tab-content">
            <div class="tab-pane fade show active" id="tabLogin">
              <form id="modalLoginForm" class="d-grid gap-3">
                <div><label class="form-label small">Email</label><input type="email" name="email" class="form-control custom-input" required placeholder="you@example.com"></div>
                <div><label class="form-label small">Password</label><input type="password" name="password" class="form-control custom-input" required placeholder="Enter password"></div>
                <button type="submit" class="btn btn-accent fw-semibold">Sign In</button>
              </form>
            </div>
            <div class="tab-pane fade" id="tabRegister">
              <form id="modalRegisterForm" class="d-grid gap-3">
                <div><label class="form-label small">Full Name</label><input type="text" name="name" class="form-control custom-input" required placeholder="Alex Morgan"></div>
                <div><label class="form-label small">Email</label><input type="email" name="email" class="form-control custom-input" required placeholder="you@example.com"></div>
                <div><label class="form-label small">Password (6+ chars)</label><input type="password" name="password" minlength="6" class="form-control custom-input" required placeholder="Create password"></div>
                <button type="submit" class="btn btn-accent fw-semibold">Create Account</button>
              </form>
            </div>
            <div class="tab-pane fade" id="tabOrders">
              <div id="accountStatusBox" class="mb-3"></div>
              <div id="orderHistoryList" class="d-grid gap-2 small"></div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Toast Notification -->
  <div class="position-fixed bottom-0 start-50 translate-middle-x p-3" style="z-index: 1090">
    <div id="jarvisToast" class="toast align-items-center text-bg-dark border border-secondary" role="alert">
      <div class="d-flex">
        <div class="toast-body fw-medium" id="jarvisToastMsg">Updated!</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
      </div>
    </div>
  </div>

  <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
  <script src="{prefix}assets/js/script.js"></script>"""


def build_professional_website_files(
    task: str,
    folder_name: str,
    image_rel_paths: Dict[str, str],
    profile: Optional[Dict] = None,
) -> Dict[str, str]:
    """
    Generates a full Bootstrap 5 multi-page website (`index.html`, `pages/<catalog>.html`,
    `pages/about.html`, `pages/contact.html`, `pages/login.html`, `assets/css/style.css`,
    `assets/js/script.js`) with 100% consistent navbar/footer, Auth system, Online Order system,
    and topic-matched optimized images.
    """
    profile = profile or analyze_website_topic(task, folder_name)
    brand = profile["brand"]
    tagline = profile["tagline"]
    accent = profile["accent"]
    accent_dark = profile["accent_dark"]
    bg = profile["bg"]
    surface = profile["surface"]
    text_col = profile["text"]
    muted = profile["muted"]
    page_label = profile["page_label"]
    page_file = profile["page_file"]
    cta_primary = profile["cta_primary"]
    cta_secondary = profile["cta_secondary"]
    order_verb = profile.get("order_verb", "Add to Order")
    domain_email = f"hello@{re.sub(r'[^a-z0-9]', '', brand.lower()) or 'studio'}.com"

    hero_img = image_rel_paths.get("hero", "assets/images/hero.jpg")
    about_img = image_rel_paths.get("about", hero_img)
    gallery_img = image_rel_paths.get("gallery_1", about_img)
    item_slots = ["item_1", "item_2", "item_3", "item_4", "item_5", "item_6", "item_7", "item_8"]
    card_images = [image_rel_paths.get(k, hero_img) for k in item_slots]

    items = profile["items"]
    categories = ["All"] + list(dict.fromkeys(item[1] for item in items))
    filter_pills = "\n          ".join(
        f'<button type="button" class="btn btn-sm rounded-pill filter-btn{" active" if i == 0 else ""}" data-filter="{html.escape(cat)}">{html.escape(cat)}</button>'
        for i, cat in enumerate(categories)
    )

    def _build_cards(prefix: str = "") -> str:
        out = []
        for idx, (title, category, price, desc, badge) in enumerate(items):
            img_path = f"{prefix}{card_images[idx % len(card_images)]}"
            num_match = re.search(r"([0-9]+(?:\.[0-9]+)?)", price.replace(",", ""))
            numeric_price = num_match.group(1) if num_match else "25.00"
            rating = f"{4.7 + (idx % 3) * 0.1:.1f}"
            out.append(
                f'''        <div class="col-md-6 col-lg-3 catalog-col" data-category="{html.escape(category)}" data-title="{html.escape(title.lower())}" data-price="{numeric_price}">
          <div class="card h-100 jarvis-card overflow-hidden">
            <div class="position-relative card-img-wrap">
              <img src="{img_path}" class="card-img-top" alt="{html.escape(title)}" loading="lazy">
              <span class="badge bg-dark bg-opacity-75 position-absolute top-0 start-0 m-2 rounded-pill px-3 py-2">{html.escape(badge)}</span>
              <span class="badge bg-accent text-white position-absolute top-0 end-0 m-2 rounded-pill px-2 py-1"><i class="bi bi-star-fill me-1"></i>{rating}</span>
            </div>
            <div class="card-body d-flex flex-column">
              <div class="d-flex justify-content-between align-items-center mb-1 small">
                <span class="text-accent fw-bold text-uppercase">{html.escape(category)}</span>
                <span class="fw-bold fs-6">{html.escape(price)}</span>
              </div>
              <h5 class="card-title fw-bold mb-2">{html.escape(title)}</h5>
              <p class="card-text small text-muted-custom flex-grow-1">{html.escape(desc)}</p>
              <button type="button" class="btn btn-accent w-100 rounded-3 mt-2 add-cart-btn" data-id="item-{idx}" data-title="{html.escape(title)}" data-price="{numeric_price}" data-img="{card_images[idx % len(card_images)]}">
                <i class="bi bi-cart-plus me-1"></i>{html.escape(order_verb)}
              </button>
            </div>
          </div>
        </div>'''
            )
        return "\n".join(out)

    home_cards = _build_cards("")
    subpage_cards = _build_cards("../")

    highlights_html = "\n".join(
        f'''        <div class="col-md-4">
          <div class="stat-box p-4 rounded-4 h-100">
            <h4 class="fw-bold text-accent mb-1">{html.escape(h_t)}</h4>
            <p class="small text-muted-custom mb-0">{html.escape(h_d)}</p>
          </div>
        </div>'''
        for h_t, h_d in profile["highlights"]
    )

    faqs = profile.get("faqs", [])
    faq_html = "\n".join(
        f'''          <div class="accordion-item jarvis-accordion-item">
            <h2 class="accordion-header">
              <button class="accordion-button{' collapsed' if i > 0 else ''}" type="button" data-bs-toggle="collapse" data-bs-target="#faq{i}">{html.escape(q)}</button>
            </h2>
            <div id="faq{i}" class="accordion-collapse collapse{' show' if i == 0 else ''}" data-bs-parent="#faqAccordion">
              <div class="accordion-body text-muted-custom small">{html.escape(a)}</div>
            </div>
          </div>'''
        for i, (q, a) in enumerate(faqs)
    )

    css_code = f""":root {{
  --bg: {bg};
  --surface: {surface};
  --surface-soft: rgba(255, 255, 255, 0.05);
  --text: {text_col};
  --muted: {muted};
  --accent: {accent};
  --accent-dark: {accent_dark};
  --border: rgba(255, 255, 255, 0.12);
}}

body.light-theme {{
  --bg: #f8f6f3;
  --surface: #ffffff;
  --surface-soft: #efeae4;
  --text: #1c1917;
  --muted: #57534e;
  --border: rgba(28, 25, 23, 0.12);
}}

body {{
  font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif;
  background-color: var(--bg);
  color: var(--text);
  transition: background-color 0.25s ease, color 0.25s ease;
}}

h1, h2, h3, h4, .navbar-brand {{
  font-family: 'Playfair Display', Georgia, serif;
}}

.text-accent {{ color: var(--accent) !important; }}
.bg-accent {{ background-color: var(--accent) !important; }}
.text-muted-custom {{ color: var(--muted) !important; }}

.jarvis-navbar {{
  background: rgba(12, 13, 18, 0.88);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border);
}}
body.light-theme .jarvis-navbar {{
  background: rgba(255, 255, 255, 0.92);
}}
.jarvis-navbar .navbar-brand,
.jarvis-navbar .nav-link {{
  color: var(--text) !important;
}}
.jarvis-navbar .nav-link.active,
.jarvis-navbar .nav-link:hover {{
  color: var(--accent) !important;
}}
.brand-dot {{
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--accent);
  display: inline-block;
}}

.btn-accent {{
  background-color: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}}
.btn-accent:hover {{
  background-color: var(--accent-dark);
  border-color: var(--accent-dark);
  color: #ffffff;
}}
.btn-outline-accent {{
  border: 1px solid var(--accent);
  color: var(--accent);
  background: transparent;
}}
.btn-outline-accent:hover {{
  background-color: var(--accent);
  color: #ffffff;
}}
.btn-surface {{
  background: var(--surface-soft);
  border: 1px solid var(--border);
  color: var(--text);
}}

.hero-banner {{
  position: relative;
  min-height: 86vh;
  display: flex;
  align-items: center;
  overflow: hidden;
}}
.hero-bg-img {{
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  filter: brightness(0.62) saturate(1.08);
  z-index: 0;
}}
.hero-gradient {{
  position: absolute;
  inset: 0;
  background:
    radial-gradient(circle at 80% 25%, rgba(255, 255, 255, 0.08), transparent 45%),
    linear-gradient(105deg, rgba(8, 10, 14, 0.86) 24%, rgba(8, 10, 14, 0.28) 100%);
  z-index: 1;
}}
.hero-inner {{
  position: relative;
  z-index: 2;
  color: #ffffff;
}}
.hero-feature-glass {{
  background: rgba(18, 22, 30, 0.72);
  backdrop-filter: blur(18px);
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 22px;
  overflow: hidden;
  box-shadow: 0 28px 65px rgba(0, 0, 0, 0.45);
}}
.reveal-up {{
  opacity: 0;
  transform: translateY(20px);
  transition: opacity 0.55s ease, transform 0.55s ease;
}}
.reveal-up.is-visible {{
  opacity: 1;
  transform: translateY(0);
}}

.stat-box, .jarvis-card, .jarvis-panel, .jarvis-modal, .jarvis-offcanvas, .jarvis-accordion-item {{
  background-color: var(--surface) !important;
  color: var(--text) !important;
  border: 1px solid var(--border) !important;
}}

.jarvis-card {{
  border-radius: 16px;
  transition: transform 0.25s ease, box-shadow 0.25s ease;
}}
.jarvis-card:hover {{
  transform: translateY(-6px);
  box-shadow: 0 20px 40px rgba(0, 0, 0, 0.3);
}}
.card-img-wrap {{
  aspect-ratio: 4 / 3;
  overflow: hidden;
}}
.card-img-wrap img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.35s ease;
}}
.jarvis-card:hover .card-img-wrap img {{
  transform: scale(1.06);
}}

.filter-btn {{
  background: var(--surface);
  color: var(--muted);
  border: 1px solid var(--border);
}}
.filter-btn.active, .filter-btn:hover {{
  background: var(--accent);
  color: #ffffff;
  border-color: var(--accent);
}}

.gallery-tile {{
  border-radius: 14px;
  overflow: hidden;
  aspect-ratio: 4 / 3;
  border: 1px solid var(--border);
}}
.gallery-tile img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
}}

.custom-input {{
  background-color: var(--bg) !important;
  color: var(--text) !important;
  border: 1px solid var(--border) !important;
}}
.custom-input::placeholder {{
  color: var(--muted);
}}
.jarvis-accordion-item .accordion-button {{
  background-color: var(--surface);
  color: var(--text);
  box-shadow: none;
}}

.jarvis-footer {{
  background-color: var(--surface);
  border-top: 1px solid var(--border);
}}
.footer-link {{
  color: var(--muted);
  text-decoration: none;
}}
.footer-link:hover {{
  color: var(--accent);
}}
.social-pill {{
  width: 34px;
  height: 34px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--surface-soft);
  border: 1px solid var(--border);
  color: var(--text);
  text-decoration: none;
}}
.social-pill:hover {{
  background: var(--accent);
  color: #fff;
}}
"""

    js_code = """document.addEventListener("DOMContentLoaded", () => {
  const assetPrefix = window.location.pathname.includes("/pages/") ? "../" : "";
  const showToast = (msg) => {
    const el = document.getElementById("jarvisToast");
    const body = document.getElementById("jarvisToastMsg");
    if (body) body.textContent = msg;
    if (el && window.bootstrap && bootstrap.Toast) {
      bootstrap.Toast.getOrCreateInstance(el).show();
    }
  };

  // 1. Theme Sync
  if (localStorage.getItem("jarvis-web-theme") === "light") {
    document.body.classList.add("light-theme");
  }
  document.querySelectorAll(".theme-toggle-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.body.classList.toggle("light-theme");
      const mode = document.body.classList.contains("light-theme") ? "light" : "dark";
      localStorage.setItem("jarvis-web-theme", mode);
    });
  });

  // 2. Login / Register Auth System
  const getUsers = () => JSON.parse(localStorage.getItem("jarvis-web-users") || "[]");
  const getSession = () => JSON.parse(localStorage.getItem("jarvis-web-session") || "null");
  const getOrders = () => JSON.parse(localStorage.getItem("jarvis-web-orders") || "[]");

  const syncAuthUI = () => {
    const user = getSession();
    document.querySelectorAll(".nav-auth-label").forEach((el) => {
      el.textContent = user ? user.name.split(" ")[0] : "Login / Register";
    });
    const statusBox = document.getElementById("accountStatusBox");
    if (statusBox) {
      statusBox.innerHTML = user
        ? `<div class="p-3 rounded-3 border border-secondary d-flex justify-content-between align-items-center">
             <div><div class="fw-bold">${user.name}</div><div class="text-muted-custom">${user.email}</div></div>
             <button class="btn btn-sm btn-outline-danger" id="logoutBtn">Logout</button>
           </div>`
        : `<div class="small text-muted-custom">Signed in as Guest. Login or register to save orders to your profile.</div>`;
      const loBtn = document.getElementById("logoutBtn");
      if (loBtn) {
        loBtn.addEventListener("click", () => {
          localStorage.removeItem("jarvis-web-session");
          syncAuthUI();
          showToast("Signed out cleanly.");
        });
      }
    }
    const orderList = document.getElementById("orderHistoryList");
    if (orderList) {
      const orders = getOrders();
      orderList.innerHTML = orders.length
        ? orders.slice().reverse().map((o) => `
            <div class="p-2 rounded border border-secondary border-opacity-50">
              <div class="d-flex justify-content-between fw-bold"><span>#${o.id}</span><span class="text-accent">$${o.total.toFixed(2)}</span></div>
              <div class="text-muted-custom">${o.items.map((i) => `${i.title} x${i.qty}`).join(", ")}</div>
              <div class="text-muted-custom">${o.payment} • ${o.date}</div>
            </div>`).join("")
        : `<div class="text-muted-custom">No orders placed yet. Add items to your Order Bag!</div>`;
    }
  };

  const handleRegister = (form) => {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const name = form.querySelector("[name='name']").value.trim();
      const email = form.querySelector("[name='email']").value.trim().toLowerCase();
      const password = form.querySelector("[name='password']").value;
      const users = getUsers();
      if (users.some((u) => u.email === email)) {
        showToast("Account already exists. Please login.");
        return;
      }
      const newUser = { name, email, password };
      users.push(newUser);
      localStorage.setItem("jarvis-web-users", JSON.stringify(users));
      localStorage.setItem("jarvis-web-session", JSON.stringify({ name, email }));
      form.reset();
      syncAuthUI();
      showToast(`Welcome aboard, ${name}! Account registered.`);
    });
  };

  const handleLogin = (form) => {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const email = form.querySelector("[name='email']").value.trim().toLowerCase();
      const password = form.querySelector("[name='password']").value;
      const found = getUsers().find((u) => u.email === email && u.password === password);
      if (!found) {
        showToast("Invalid email or password. Try registering first.");
        return;
      }
      localStorage.setItem("jarvis-web-session", JSON.stringify({ name: found.name, email: found.email }));
      form.reset();
      syncAuthUI();
      showToast(`Welcome back, ${found.name}!`);
    });
  };

  ["modalRegisterForm", "pageRegisterForm"].forEach((id) => {
    const f = document.getElementById(id);
    if (f) handleRegister(f);
  });
  ["modalLoginForm", "pageLoginForm"].forEach((id) => {
    const f = document.getElementById(id);
    if (f) handleLogin(f);
  });

  // 3. Online Order Cart & Checkout System
  let cart = JSON.parse(localStorage.getItem("jarvis-web-cart") || "[]");
  let promoApplied = localStorage.getItem("jarvis-web-promo") === "WELCOME10";

  const saveCart = () => localStorage.setItem("jarvis-web-cart", JSON.stringify(cart));

  const renderCart = () => {
    const totalCount = cart.reduce((acc, item) => acc + item.qty, 0);
    document.querySelectorAll(".cart-count").forEach((el) => (el.textContent = String(totalCount)));

    const container = document.getElementById("cartItemsContainer");
    const subEl = document.getElementById("cartSubtotal");
    const discEl = document.getElementById("cartDiscount");
    const totEl = document.getElementById("cartTotal");
    if (!container) return;

    if (!cart.length) {
      container.innerHTML = `<div class="text-center py-5 text-muted-custom"><i class="bi bi-bag fs-1 d-block mb-2"></i>Your order bag is empty.</div>`;
    } else {
      container.innerHTML = cart.map((item, idx) => `
        <div class="d-flex align-items-center gap-2 p-2 mb-2 rounded-3 border border-secondary border-opacity-25">
          <img src="${assetPrefix}${item.img}" alt="${item.title}" style="width:52px;height:52px;object-fit:cover;border-radius:8px;">
          <div class="flex-grow-1 min-w-0">
            <div class="fw-semibold small text-truncate">${item.title}</div>
            <div class="small text-accent">$${(item.price * item.qty).toFixed(2)}</div>
          </div>
          <div class="btn-group btn-group-sm">
            <button class="btn btn-surface cart-dec" data-idx="${idx}">-</button>
            <span class="btn btn-surface disabled">${item.qty}</span>
            <button class="btn btn-surface cart-inc" data-idx="${idx}">+</button>
          </div>
        </div>`).join("");

      container.querySelectorAll(".cart-inc").forEach((b) => {
        b.addEventListener("click", () => { cart[Number(b.dataset.idx)].qty += 1; saveCart(); renderCart(); });
      });
      container.querySelectorAll(".cart-dec").forEach((b) => {
        b.addEventListener("click", () => {
          const i = Number(b.dataset.idx);
          if (cart[i].qty > 1) cart[i].qty -= 1;
          else cart.splice(i, 1);
          saveCart();
          renderCart();
        });
      });
    }

    const subtotal = cart.reduce((s, it) => s + it.price * it.qty, 0);
    const discount = promoApplied ? subtotal * 0.1 : 0;
    const total = Math.max(0, subtotal - discount);
    if (subEl) subEl.textContent = `$${subtotal.toFixed(2)}`;
    if (discEl) discEl.textContent = `-$${discount.toFixed(2)}`;
    if (totEl) totEl.textContent = `$${total.toFixed(2)}`;
  };

  document.body.addEventListener("click", (e) => {
    const btn = e.target.closest(".add-cart-btn");
    if (!btn) return;
    const id = btn.dataset.id;
    const title = btn.dataset.title;
    const price = parseFloat(btn.dataset.price || "10");
    const img = btn.dataset.img || "assets/images/item_1.jpg";
    const existing = cart.find((c) => c.id === id);
    if (existing) existing.qty += 1;
    else cart.push({ id, title, price, img, qty: 1 });
    saveCart();
    renderCart();
    showToast(`Added "${title}" to your Order Bag.`);
  });

  const promoBtn = document.getElementById("applyPromoBtn");
  if (promoBtn) {
    promoBtn.addEventListener("click", () => {
      const code = (document.getElementById("promoInput")?.value || "").trim().toUpperCase();
      if (code === "WELCOME10") {
        promoApplied = true;
        localStorage.setItem("jarvis-web-promo", "WELCOME10");
        renderCart();
        showToast("10% promo discount applied!");
      } else {
        showToast("Try code WELCOME10 for 10% off.");
      }
    });
  }

  const clearCartBtn = document.getElementById("clearCartBtn");
  if (clearCartBtn) {
    clearCartBtn.addEventListener("click", () => {
      cart = [];
      saveCart();
      renderCart();
      showToast("Order bag cleared.");
    });
  }

  const checkoutForm = document.getElementById("checkoutForm");
  if (checkoutForm) {
    checkoutForm.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!cart.length) {
        showToast("Please add at least one item before ordering.");
        return;
      }
      const subtotal = cart.reduce((s, it) => s + it.price * it.qty, 0);
      const total = promoApplied ? subtotal * 0.9 : subtotal;
      const order = {
        id: "ORD-" + String(Date.now()).slice(-6),
        name: document.getElementById("orderName").value.trim(),
        address: document.getElementById("orderAddress").value.trim(),
        payment: document.getElementById("orderPayment").value,
        items: cart.map((c) => ({ ...c })),
        total,
        date: new Date().toLocaleString(),
      };
      const orders = getOrders();
      orders.push(order);
      localStorage.setItem("jarvis-web-orders", JSON.stringify(orders));
      cart = [];
      saveCart();
      renderCart();
      checkoutForm.reset();
      syncAuthUI();
      showToast(`Order #${order.id} confirmed! Total $${total.toFixed(2)}`);
    });
  }

  // 4. Category Filter + Live Search + Sort
  let activeCategory = "All";
  const applyCatalogFilters = () => {
    const q = (document.getElementById("catalogSearch")?.value || "").trim().toLowerCase();
    const sortVal = document.getElementById("catalogSort")?.value || "featured";
    const cols = Array.from(document.querySelectorAll(".catalog-col"));
    if (!cols.length) return;
    const parent = cols[0].parentElement;
    if (sortVal === "price-asc") cols.sort((a, b) => parseFloat(a.dataset.price) - parseFloat(b.dataset.price));
    else if (sortVal === "price-desc") cols.sort((a, b) => parseFloat(b.dataset.price) - parseFloat(a.dataset.price));
    cols.forEach((col) => {
      parent.appendChild(col);
      const catOk = activeCategory === "All" || col.dataset.category === activeCategory;
      const qOk = !q || (col.dataset.title || "").includes(q);
      col.style.display = catOk && qOk ? "" : "none";
    });
  };

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeCategory = btn.dataset.filter || "All";
      applyCatalogFilters();
    });
  });
  document.getElementById("catalogSearch")?.addEventListener("input", applyCatalogFilters);
  document.getElementById("catalogSort")?.addEventListener("change", applyCatalogFilters);

  const heroQuickForm = document.getElementById("heroQuickForm");
  if (heroQuickForm) {
    heroQuickForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const qVal = document.getElementById("heroQuickSearch")?.value || "";
      const cs = document.getElementById("catalogSearch");
      if (cs) {
        cs.value = qVal;
        cs.dispatchEvent(new Event("input"));
      }
      document.getElementById("catalog")?.scrollIntoView({ behavior: "smooth" });
    });
  }

  // 5. Contact / Newsletter Forms
  document.querySelectorAll(".contact-submit-form").forEach((f) => {
    f.addEventListener("submit", (e) => {
      e.preventDefault();
      f.reset();
      showToast("Inquiry received! Our team will reach out shortly.");
    });
  });
  document.querySelectorAll(".newsletter-form").forEach((f) => {
    f.addEventListener("submit", (e) => {
      e.preventDefault();
      f.reset();
      showToast("Subscribed! Enjoy 10% off with code WELCOME10.");
    });
  });

  // 6. Scroll-reveal choreography
  const revealEls = document.querySelectorAll(".reveal-up, .jarvis-card, .stat-box");
  if ("IntersectionObserver" in window) {
    const obs = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          obs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08 });
    revealEls.forEach((el) => {
      el.classList.add("reveal-up");
      obs.observe(el);
    });
  }

  renderCart();
  syncAuthUI();
});
"""

    _hero_p_m = re.search(r"([0-9]+(?:\.[0-9]+)?)", items[0][2].replace(",", "")) if items else None
    hero_item_price = _hero_p_m.group(1) if _hero_p_m else "25.00"

    hero_slides = []
    for s_idx in range(min(3, len(items))):
        it = items[s_idx]
        s_m = re.search(r"([0-9]+(?:\.[0-9]+)?)", it[2].replace(",", ""))
        s_price = s_m.group(1) if s_m else hero_item_price
        s_img = card_images[s_idx % len(card_images)]
        hero_slides.append(
            f'''                <div class="carousel-item{' active' if s_idx == 0 else ''}">
                  <img src="{s_img}" alt="{html.escape(it[0])}" style="width:100%;height:265px;object-fit:cover;">
                  <div class="p-4 text-white">
                    <div class="d-flex justify-content-between align-items-center mb-1">
                      <span class="badge bg-accent rounded-pill">{html.escape(it[4])}</span>
                      <strong class="fs-5">{html.escape(it[2])}</strong>
                    </div>
                    <h5 class="fw-bold mb-1">{html.escape(it[0])}</h5>
                    <p class="small opacity-75 mb-3">{html.escape(it[3])}</p>
                    <button type="button" class="btn btn-sm btn-accent rounded-pill px-3 add-cart-btn" data-id="item-{s_idx}" data-title="{html.escape(it[0])}" data-price="{s_price}" data-img="{s_img}">
                      <i class="bi bi-cart-plus me-1"></i>Quick {html.escape(order_verb)}
                    </button>
                  </div>
                </div>'''
        )
    hero_carousel_slides = "\n".join(hero_slides)

    index_html = f"""<!DOCTYPE html>
<html lang="en">
{_render_head("Home", brand, "")}
<body>
{_render_navbar(brand, page_label, page_file, "home", "")}

  <main>
    <section class="hero-banner">
      <img src="{hero_img}" alt="{html.escape(brand)} hero showcase" class="hero-bg-img">
      <div class="hero-gradient"></div>
      <div class="container hero-inner py-5">
        <div class="row align-items-center g-5">
          <div class="col-lg-7">
            <span class="badge rounded-pill bg-accent px-3 py-2 mb-3 text-uppercase">Welcome to <span data-brand-text>{html.escape(brand)}</span></span>
            <h1 class="display-3 fw-bold mb-3">Crafted Perfection &amp; Seamless Experience</h1>
            <p class="lead mb-4 opacity-90">{html.escape(tagline)}</p>
            <form id="heroQuickForm" class="d-flex gap-2 mb-4 p-1 rounded-pill bg-dark bg-opacity-50 border border-light border-opacity-25" style="max-width:480px;">
              <input id="heroQuickSearch" type="search" class="form-control border-0 bg-transparent text-white shadow-none ps-3" placeholder="Search {html.escape(page_label.lower())} or packages...">
              <button type="submit" class="btn btn-accent rounded-pill px-4">Explore</button>
            </form>
            <div class="d-flex flex-wrap gap-3 mb-4">
              <a href="#catalog" class="btn btn-lg btn-accent rounded-pill px-4">{html.escape(cta_primary)}</a>
              <a href="pages/contact.html" class="btn btn-lg btn-outline-light rounded-pill px-4">{html.escape(cta_secondary)}</a>
            </div>
            <div class="d-flex flex-wrap gap-4 small text-light opacity-85">
              <span><i class="bi bi-star-fill text-warning me-1"></i>4.9 / 5 Guest Rating</span>
              <span><i class="bi bi-shield-check text-accent me-1"></i>Verified Quality</span>
              <span><i class="bi bi-lightning-charge text-accent me-1"></i>Instant Online Order</span>
            </div>
          </div>
          <div class="col-lg-5 d-none d-lg-block">
            <div class="hero-feature-glass">
              <div id="heroSpotlightCarousel" class="carousel slide" data-bs-ride="carousel" data-bs-interval="4000">
                <div class="carousel-inner">
{hero_carousel_slides}
                </div>
                <button class="carousel-control-prev" type="button" data-bs-target="#heroSpotlightCarousel" data-bs-slide="prev" style="width:12%;height:265px;">
                  <span class="carousel-control-prev-icon"></span>
                </button>
                <button class="carousel-control-next" type="button" data-bs-target="#heroSpotlightCarousel" data-bs-slide="next" style="width:12%;height:265px;">
                  <span class="carousel-control-next-icon"></span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="container" style="margin-top: -2.8rem; position: relative; z-index: 5;">
      <div class="row g-3">
{highlights_html}
      </div>
    </section>

    <section class="py-5 my-4" id="catalog">
      <div class="container">
        <div class="d-flex flex-wrap justify-content-between align-items-end gap-3 mb-4">
          <div>
            <span class="text-accent fw-bold small text-uppercase">Curated Selection</span>
            <h2 class="fw-bold mb-0">Featured {html.escape(page_label)}</h2>
          </div>
          <div class="d-flex flex-wrap gap-2">
            <input type="search" id="catalogSearch" class="form-control form-control-sm custom-input" style="width:210px;" placeholder="Search {html.escape(page_label.lower())}...">
            <select id="catalogSort" class="form-select form-select-sm custom-input" style="width:155px;">
              <option value="featured">Sort: Featured</option>
              <option value="price-asc">Price: Low to High</option>
              <option value="price-desc">Price: High to Low</option>
            </select>
          </div>
        </div>

        <div class="d-flex flex-wrap gap-2 mb-4">
          {filter_pills}
        </div>

        <div class="row g-4" id="catalogGrid">
{home_cards}
        </div>
      </div>
    </section>

    <section class="py-5">
      <div class="container">
        <div class="row align-items-center g-5">
          <div class="col-lg-6">
            <div class="gallery-tile shadow"><img src="{about_img}" alt="About {html.escape(brand)}" loading="lazy"></div>
          </div>
          <div class="col-lg-6">
            <span class="text-accent fw-bold small text-uppercase">Why Choose Us</span>
            <h2 class="fw-bold mb-3">Designed Around Quality &amp; Convenience</h2>
            <p class="text-muted-custom mb-4">{html.escape(tagline)}</p>
            <div class="row g-3 mb-4 small">
              <div class="col-6"><i class="bi bi-check-circle-fill text-accent me-2"></i>Online Order Tracking</div>
              <div class="col-6"><i class="bi bi-check-circle-fill text-accent me-2"></i>Verified Quality Guarantee</div>
              <div class="col-6"><i class="bi bi-check-circle-fill text-accent me-2"></i>Member Rewards Account</div>
              <div class="col-6"><i class="bi bi-check-circle-fill text-accent me-2"></i>24/7 Friendly Support</div>
            </div>
            <a href="pages/about.html" class="btn btn-outline-accent rounded-pill px-4">Read Our Story</a>
          </div>
        </div>
      </div>
    </section>

    <section class="py-5">
      <div class="container">
        <div class="mb-4">
          <span class="text-accent fw-bold small text-uppercase">Visual Tour</span>
          <h2 class="fw-bold">Inside <span data-brand-text>{html.escape(brand)}</span></h2>
        </div>
        <div class="row g-3">
          <div class="col-6 col-md-3"><div class="gallery-tile"><img src="{hero_img}" alt="Showcase 1" loading="lazy"></div></div>
          <div class="col-6 col-md-3"><div class="gallery-tile"><img src="{card_images[0]}" alt="Showcase 2" loading="lazy"></div></div>
          <div class="col-6 col-md-3"><div class="gallery-tile"><img src="{card_images[1]}" alt="Showcase 3" loading="lazy"></div></div>
          <div class="col-6 col-md-3"><div class="gallery-tile"><img src="{gallery_img}" alt="Showcase 4" loading="lazy"></div></div>
        </div>
      </div>
    </section>

    <section class="py-5">
      <div class="container">
        <div class="mb-4">
          <span class="text-accent fw-bold small text-uppercase">Testimonials</span>
          <h2 class="fw-bold">Trusted by Our Community</h2>
        </div>
        <div class="row g-4 mb-5">
          <div class="col-md-4"><div class="jarvis-panel p-4 rounded-4 h-100"><div class="text-warning mb-2"><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i></div><p class="small text-muted-custom fst-italic">"The seamless online ordering and quality exceeded expectations. Truly thoughtful presentation from start to finish."</p><strong class="small">Aarav Sen — Verified Customer</strong></div></div>
          <div class="col-md-4"><div class="jarvis-panel p-4 rounded-4 h-100"><div class="text-warning mb-2"><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i></div><p class="small text-muted-custom fst-italic">"Clean, fast, and reliable every single time. Creating an account lets me track my favorite orders in seconds."</p><strong class="small">Maya Kapoor — Design Lead</strong></div></div>
          <div class="col-md-4"><div class="jarvis-panel p-4 rounded-4 h-100"><div class="text-warning mb-2"><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i><i class="bi bi-star-fill"></i></div><p class="small text-muted-custom fst-italic">"Responsive support and consistent excellence. Easily my top recommendation for friends and family."</p><strong class="small">Rohan Das — Regular Member</strong></div></div>
        </div>
        <div class="row g-4">
          <div class="col-lg-6">
            <span class="text-accent fw-bold small text-uppercase">FAQ</span>
            <h2 class="fw-bold mb-4">Frequently Asked Questions</h2>
            <div class="accordion" id="faqAccordion">
{faq_html}
            </div>
          </div>
          <div class="col-lg-6">
            <div class="jarvis-panel p-4 p-md-5 rounded-4 h-100">
              <span class="text-accent fw-bold small text-uppercase">Quick Inquiry</span>
              <h3 class="fw-bold mb-3">Send Us a Message</h3>
              <form class="contact-submit-form d-grid gap-3">
                <input type="text" class="form-control custom-input" placeholder="Full Name" required>
                <input type="email" class="form-control custom-input" placeholder="Email Address" required>
                <textarea class="form-control custom-input" rows="3" placeholder="Reservation time, custom request, or question..." required></textarea>
                <button type="submit" class="btn btn-accent fw-semibold">Send Message</button>
              </form>
            </div>
          </div>
        </div>
      </div>
    </section>
  </main>

{_render_footer(brand, tagline, page_label, page_file, domain_email, "")}
{_render_shared_overlays(brand, "")}
</body>
</html>
"""

    catalog_html = f"""<!DOCTYPE html>
<html lang="en">
{_render_head(page_label, brand, "../")}
<body>
{_render_navbar(brand, page_label, page_file, "catalog", "../")}

  <main class="py-5">
    <div class="container">
      <div class="d-flex flex-wrap justify-content-between align-items-end gap-3 mb-4">
        <div>
          <span class="text-accent fw-bold small text-uppercase">Complete Collection</span>
          <h1 class="fw-bold mb-1"><span data-brand-text>{html.escape(brand)}</span> {html.escape(page_label)}</h1>
          <p class="text-muted-custom mb-0">{html.escape(tagline)}</p>
        </div>
        <div class="d-flex flex-wrap gap-2">
          <input type="search" id="catalogSearch" class="form-control form-control-sm custom-input" style="width:220px;" placeholder="Search items...">
          <select id="catalogSort" class="form-select form-select-sm custom-input" style="width:155px;">
            <option value="featured">Sort: Featured</option>
            <option value="price-asc">Price: Low to High</option>
            <option value="price-desc">Price: High to Low</option>
          </select>
        </div>
      </div>
      <div class="d-flex flex-wrap gap-2 mb-4">
        {filter_pills}
      </div>
      <div class="row g-4" id="catalogGrid">
{subpage_cards}
      </div>
    </div>
  </main>

{_render_footer(brand, tagline, page_label, page_file, domain_email, "../")}
{_render_shared_overlays(brand, "../")}
</body>
</html>
"""

    about_html = f"""<!DOCTYPE html>
<html lang="en">
{_render_head("About Us", brand, "../")}
<body>
{_render_navbar(brand, page_label, page_file, "about", "../")}

  <main class="py-5">
    <div class="container">
      <div class="row align-items-center g-5 mb-5">
        <div class="col-lg-6">
          <span class="text-accent fw-bold small text-uppercase">Our Story</span>
          <h1 class="display-5 fw-bold mb-3">Crafting Excellence Every Single Day</h1>
          <p class="lead text-muted-custom">{html.escape(tagline)}</p>
          <p class="text-muted-custom">Founded with an obsession for craftsmanship, warm service, and speed, <span data-brand-text>{html.escape(brand)}</span> pairs trusted quality with modern online ordering and dedicated support.</p>
          <a href="{page_file}" class="btn btn-accent rounded-pill px-4 mt-2">Browse {html.escape(page_label)}</a>
        </div>
        <div class="col-lg-6">
          <div class="gallery-tile shadow"><img src="../{about_img}" alt="About {html.escape(brand)}"></div>
        </div>
      </div>
      <div class="row g-3">
{highlights_html}
      </div>
    </div>
  </main>

{_render_footer(brand, tagline, page_label, page_file, domain_email, "../")}
{_render_shared_overlays(brand, "../")}
</body>
</html>
"""

    contact_html = f"""<!DOCTYPE html>
<html lang="en">
{_render_head("Contact", brand, "../")}
<body>
{_render_navbar(brand, page_label, page_file, "contact", "../")}

  <main class="py-5">
    <div class="container">
      <div class="row g-4">
        <div class="col-lg-5">
          <div class="jarvis-panel p-4 rounded-4 h-100">
            <span class="text-accent fw-bold small text-uppercase">Contact &amp; Location</span>
            <h1 class="fw-bold mb-3">Visit <span data-brand-text>{html.escape(brand)}</span></h1>
            <p class="text-muted-custom mb-4">{html.escape(tagline)}</p>
            <div class="d-grid gap-3 small">
              <div><i class="bi bi-geo-alt-fill text-accent me-2"></i><strong data-contact-address>42 Parkside Avenue, Central District</strong></div>
              <div><i class="bi bi-telephone-fill text-accent me-2"></i><strong data-contact-phone>+1 (555) 234-8910</strong></div>
              <div><i class="bi bi-envelope-fill text-accent me-2"></i><strong data-contact-email>{html.escape(domain_email)}</strong></div>
              <div><i class="bi bi-clock-fill text-accent me-2"></i><strong>Daily: 7:00 AM – 10:30 PM</strong></div>
            </div>
          </div>
        </div>
        <div class="col-lg-7">
          <div class="jarvis-panel p-4 p-md-5 rounded-4">
            <h2 class="fw-bold mb-3">Send Us a Direct Request</h2>
            <form class="contact-submit-form d-grid gap-3">
              <div class="row g-3">
                <div class="col-md-6"><label class="form-label small">Full Name</label><input type="text" class="form-control custom-input" required placeholder="Alex Morgan"></div>
                <div class="col-md-6"><label class="form-label small">Email</label><input type="email" class="form-control custom-input" required placeholder="you@example.com"></div>
              </div>
              <div><label class="form-label small">Phone Number</label><input type="tel" class="form-control custom-input" placeholder="+1 (555) 000-0000"></div>
              <div><label class="form-label small">Message / Booking Notes</label><textarea class="form-control custom-input" rows="4" required placeholder="How can we help today?"></textarea></div>
              <button type="submit" class="btn btn-accent btn-lg fw-semibold">Confirm &amp; Send</button>
            </form>
          </div>
        </div>
      </div>
    </div>
  </main>

{_render_footer(brand, tagline, page_label, page_file, domain_email, "../")}
{_render_shared_overlays(brand, "../")}
</body>
</html>
"""

    login_html = f"""<!DOCTYPE html>
<html lang="en">
{_render_head("Login & Register", brand, "../")}
<body>
{_render_navbar(brand, page_label, page_file, "login", "../")}

  <main class="py-5">
    <div class="container">
      <div class="row g-4 justify-content-center">
        <div class="col-md-6 col-lg-5">
          <div class="jarvis-panel p-4 rounded-4 h-100">
            <span class="text-accent fw-bold small text-uppercase">Returning Member</span>
            <h2 class="fw-bold mb-3">Sign In</h2>
            <form id="pageLoginForm" class="d-grid gap-3">
              <div><label class="form-label small">Email</label><input type="email" name="email" class="form-control custom-input" required placeholder="you@example.com"></div>
              <div><label class="form-label small">Password</label><input type="password" name="password" class="form-control custom-input" required placeholder="Your password"></div>
              <button type="submit" class="btn btn-accent fw-semibold">Login to Account</button>
            </form>
          </div>
        </div>
        <div class="col-md-6 col-lg-5">
          <div class="jarvis-panel p-4 rounded-4 h-100">
            <span class="text-accent fw-bold small text-uppercase">New Here?</span>
            <h2 class="fw-bold mb-3">Create Account</h2>
            <form id="pageRegisterForm" class="d-grid gap-3">
              <div><label class="form-label small">Full Name</label><input type="text" name="name" class="form-control custom-input" required placeholder="Alex Morgan"></div>
              <div><label class="form-label small">Email</label><input type="email" name="email" class="form-control custom-input" required placeholder="you@example.com"></div>
              <div><label class="form-label small">Password (min 6 chars)</label><input type="password" name="password" minlength="6" class="form-control custom-input" required placeholder="Create password"></div>
              <button type="submit" class="btn btn-outline-accent fw-semibold">Register Now</button>
            </form>
          </div>
        </div>
      </div>
    </div>
  </main>

{_render_footer(brand, tagline, page_label, page_file, domain_email, "../")}
{_render_shared_overlays(brand, "../")}
</body>
</html>
"""

    return {
        "index.html": index_html,
        f"pages/{page_file}": catalog_html,
        "pages/about.html": about_html,
        "pages/contact.html": contact_html,
        "pages/login.html": login_html,
        "assets/css/style.css": css_code,
        "assets/js/script.js": js_code,
    }


def build_vscode_support_files(
    brand: str,
    folder_name: str,
    image_rel_paths: Dict[str, str],
    image_sources: Dict[str, str],
    profile: Optional[Dict] = None,
) -> Dict[str, str]:
    vscode_settings = {
        "editor.formatOnSave": True,
        "files.autoSave": "afterDelay",
        "liveServer.settings.port": 5500,
        "explorer.sortOrder": "foldersNestsFiles",
    }
    vscode_extensions = {
        "recommendations": ["ritwickdey.LiveServer", "esbenp.prettier-vscode"]
    }
    metadata = {
        "brand": brand,
        "folder_name": folder_name,
        "domain": (profile or {}).get("domain", "general"),
        "page_label": (profile or {}).get("page_label", "Catalog"),
        "page_file": (profile or {}).get("page_file", "menu.html"),
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    images_list = "\n".join(
        f"- `{path}` ({image_sources.get(slot, 'collected')})"
        for slot, path in sorted(image_rel_paths.items())
    )
    readme = f"""# {brand} Website

Built with Bootstrap 5, unified navigation & footer across every page, Login/Register account management, and an Online Order & Checkout system.

## Arranged Folder Structure
- `index.html` — Home landing showcase, featured items, search/filter, gallery, FAQ & quick inquiry
- `pages/{metadata['page_file']}` — Full interactive catalog/menu with ordering & filters
- `pages/about.html` — Brand story & highlights
- `pages/contact.html` — Address, hours & direct booking form
- `pages/login.html` — Dedicated Login / Register & Member Orders page
- `assets/css/style.css` — Theme variables, Bootstrap overrides, responsive styles
- `assets/js/script.js` — Auth session, Online Cart Drawer, checkout, promo `WELCOME10`, search/sort
- `assets/images/` — Collected & optimized visual assets

## Collected Images
{images_list}
"""
    return {
        ".vscode/settings.json": json.dumps(vscode_settings, indent=2) + "\n",
        ".vscode/extensions.json": json.dumps(vscode_extensions, indent=2) + "\n",
        ".jarvis_project.json": json.dumps(metadata, indent=2) + "\n",
        "README.md": readme,
    }


# ===================== PROJECT INDEX & ITERATIVE WEBSITE MODIFIER =====================

def record_last_project(folder_path: str) -> None:
    """Persists the most recently created/modified website folder path safely."""
    try:
        data = {}
        if os.path.exists(LAST_PROJECT_INDEX_FILE):
            with open(LAST_PROJECT_INDEX_FILE, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
        recent = [p for p in data.get("recent", []) if isinstance(p, str) and p != folder_path]
        recent.insert(0, folder_path)
        data["last_project"] = folder_path
        data["recent"] = recent[:12]
        with open(LAST_PROJECT_INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def resolve_target_project_folder(cmd_text: str, search_roots: Optional[List[str]] = None) -> Optional[str]:
    """Finds an existing website project folder mentioned in the command or the most recent one."""
    roots = search_roots or [os.path.expanduser(os.path.join("~", "Desktop"))]
    c_low = (cmd_text or "").lower()

    candidates: List[str] = []
    if os.path.exists(LAST_PROJECT_INDEX_FILE):
        try:
            with open(LAST_PROJECT_INDEX_FILE, "r", encoding="utf-8") as f:
                idx_data = json.load(f) or {}
            if idx_data.get("last_project"):
                candidates.append(idx_data["last_project"])
            candidates.extend(idx_data.get("recent", []))
        except Exception:
            pass

    for root in roots:
        if os.path.isdir(root):
            for entry in os.listdir(root):
                full = os.path.join(root, entry)
                if os.path.isdir(full) and os.path.isfile(os.path.join(full, "index.html")):
                    if full not in candidates:
                        candidates.append(full)

    # Prefer explicit folder/topic name match first
    for path in candidates:
        if not os.path.isdir(path) or not os.path.isfile(os.path.join(path, "index.html")):
            continue
        base_words = [w for w in re.split(r"[_\-\s]+", os.path.basename(path).lower()) if len(w) > 2]
        if base_words and any(re.search(r"\b" + re.escape(w) + r"\b", c_low) for w in base_words if w not in {"website", "project", "folder"}):
            return path

    # Otherwise return the latest valid website project under given roots (if specified) or recent
    for path in candidates:
        if os.path.isdir(path) and os.path.isfile(os.path.join(path, "index.html")):
            if not search_roots or any(os.path.commonpath([os.path.realpath(path), os.path.realpath(r)]) == os.path.realpath(r) for r in roots):
                return path
    return None


def _collect_all_html_paths(folder_path: str) -> List[str]:
    paths: List[str] = []
    idx_file = os.path.join(folder_path, "index.html")
    if os.path.isfile(idx_file):
        paths.append(idx_file)
    pages_dir = os.path.join(folder_path, "pages")
    if os.path.isdir(pages_dir):
        for fname in sorted(os.listdir(pages_dir)):
            if fname.lower().endswith(".html"):
                paths.append(os.path.join(pages_dir, fname))
    return paths


def _build_new_card_html(title: str, category: str, price: str, desc: str, img_rel: str, prefix: str = "") -> str:
    num_m = re.search(r"([0-9]+(?:\.[0-9]+)?)", price)
    num_val = num_m.group(1) if num_m else "12.00"
    item_slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "custom"
    return f'''        <div class="col-md-6 col-lg-3 catalog-col" data-category="{html.escape(category)}" data-title="{html.escape(title.lower())}" data-price="{num_val}">
          <div class="card h-100 jarvis-card overflow-hidden">
            <div class="position-relative card-img-wrap">
              <img src="{prefix}{img_rel}" class="card-img-top" alt="{html.escape(title)}" loading="lazy">
              <span class="badge bg-dark bg-opacity-75 position-absolute top-0 start-0 m-2 rounded-pill px-3 py-2">New</span>
              <span class="badge bg-accent text-white position-absolute top-0 end-0 m-2 rounded-pill px-2 py-1"><i class="bi bi-star-fill me-1"></i>4.9</span>
            </div>
            <div class="card-body d-flex flex-column">
              <div class="d-flex justify-content-between align-items-center mb-1 small">
                <span class="text-accent fw-bold text-uppercase">{html.escape(category)}</span>
                <span class="fw-bold fs-6">{html.escape(price)}</span>
              </div>
              <h5 class="card-title fw-bold mb-2">{html.escape(title)}</h5>
              <p class="card-text small text-muted-custom flex-grow-1">{html.escape(desc)}</p>
              <button type="button" class="btn btn-accent w-100 rounded-3 mt-2 add-cart-btn" data-id="custom-{item_slug}" data-title="{html.escape(title)}" data-price="{num_val}" data-img="{img_rel}">
                <i class="bi bi-cart-plus me-1"></i>Add to Order
              </button>
            </div>
          </div>
        </div>'''


def modify_existing_website(
    folder_path: str,
    instruction: str,
    ai_modify_fn: Optional[Callable[[str, str], Optional[Dict[str, str]]]] = None,
) -> Dict:
    """
    Modifies an existing website folder consistently across Home, Pages, Navbar, Footer, CSS & JS.
    Supports live AI edits first, plus deterministic offline updates (brand rename, theme/navbar/footer
    colors, contact updates, adding new topic items + auto-collected images, or upgrading legacy layouts).
    """
    cmd = (instruction or "").strip()
    c_low = cmd.lower()
    meta_path = os.path.join(folder_path, ".jarvis_project.json")
    meta: Dict = {}
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f) or {}
        except Exception:
            meta = {}

    profile = analyze_website_topic(meta.get("domain", os.path.basename(folder_path)), os.path.basename(folder_path))
    if meta.get("brand"):
        profile["brand"] = meta["brand"]

    changed_files: List[str] = []
    applied_notes: List[str] = []

    # 1. Upgrade legacy / non-unified website if explicitly asked
    if any(k in c_low for k in ["upgrade website", "make professional", "fix navbar", "fix footer", "add login", "add register", "add order system", "use bootstrap"]):
        images_dir = os.path.join(folder_path, "assets", "images")
        os.makedirs(images_dir, exist_ok=True)
        image_rel_paths, image_sources = collect_website_images(profile.get("topic_title", folder_path), folder_path, profile=profile)
        pro_files = build_professional_website_files(profile.get("topic_title", ""), os.path.basename(folder_path), image_rel_paths, profile=profile)
        support = build_vscode_support_files(profile["brand"], os.path.basename(folder_path), image_rel_paths, image_sources, profile=profile)
        pro_files.update(support)
        for rel, content in pro_files.items():
            full_p = os.path.join(folder_path, rel)
            os.makedirs(os.path.dirname(full_p), exist_ok=True)
            with open(full_p, "w", encoding="utf-8") as f:
                f.write(content)
            changed_files.append(full_p)
        applied_notes.append("upgraded all pages to unified Bootstrap 5 layout with Login/Register and Online Order system")

    # 2. Brand / Website Name Rename across ALL HTML pages
    m_brand = re.search(
        r"\b(?:change|rename|update|set)\s+(?:the\s+)?(?:website\s+|site\s+|brand\s+)?(?:name|title|brand)\s+(?:to|as)\s+([a-zA-Z0-9\s&'\-]{2,40})",
        cmd,
        re.I,
    )
    if m_brand:
        new_brand = re.sub(r"\b(?:in\s+my\s+website|in\s+website|please)\b.*$", "", m_brand.group(1), flags=re.I).strip().title()
        if new_brand:
            for html_p in _collect_all_html_paths(folder_path):
                with open(html_p, "r", encoding="utf-8") as f:
                    txt = f.read()
                updated = re.sub(r"(<span[^>]*data-brand-text[^>]*>)(.*?)(</span>)", rf"\1{html.escape(new_brand)}\3", txt, flags=re.DOTALL | re.I)
                updated = re.sub(r"(<title>[^<]*?—\s*)([^<]+)(</title>)", rf"\1{html.escape(new_brand)}\3", updated, flags=re.I)
                if updated != txt:
                    with open(html_p, "w", encoding="utf-8") as f:
                        f.write(updated)
                    changed_files.append(html_p)
            meta["brand"] = new_brand
            applied_notes.append(f"updated brand name to '{new_brand}' across all pages")

    # 3. Color / Theme / Navbar / Footer styling update
    css_path = os.path.join(folder_path, "assets", "css", "style.css")
    if os.path.isfile(css_path):
        with open(css_path, "r", encoding="utf-8") as f:
            css_txt = f.read()
        orig_css = css_txt

        hex_match = re.search(r"#([0-9a-fA-F]{6})\b", cmd)
        chosen_hex = f"#{hex_match.group(1)}" if hex_match else None
        chosen_dark = chosen_hex
        if not chosen_hex:
            for cname, (light_h, dark_h) in _COLOR_PALETTE_MAP.items():
                if re.search(r"\b" + re.escape(cname) + r"\b", c_low):
                    chosen_hex, chosen_dark = light_h, dark_h
                    break

        if chosen_hex:
            if "navbar" in c_low:
                css_txt += f"\n/* JARVIS Custom Navbar Override */\n.jarvis-navbar {{ background: {chosen_hex} !important; }}\n"
                applied_notes.append(f"updated navbar color to {chosen_hex}")
            elif "footer" in c_low:
                css_txt += f"\n/* JARVIS Custom Footer Override */\n.jarvis-footer {{ background-color: {chosen_dark} !important; }}\n"
                applied_notes.append(f"updated footer color to {chosen_dark}")
            else:
                css_txt = re.sub(r"(--accent:\s*)#[0-9a-fA-F]{3,6}(;)", rf"\1{chosen_hex}\2", css_txt)
                css_txt = re.sub(r"(--accent-dark:\s*)#[0-9a-fA-F]{3,6}(;)", rf"\1{chosen_dark}\2", css_txt)
                applied_notes.append(f"updated website accent theme to {chosen_hex}")

        if "light mode" in c_low or "light theme" in c_low:
            css_txt = re.sub(r"(--bg:\s*)#[0-9a-fA-F]{3,6}(;)", r"\1#f8f6f3\2", css_txt)
            css_txt = re.sub(r"(--surface:\s*)#[0-9a-fA-F]{3,6}(;)", r"\1#ffffff\2", css_txt)
            css_txt = re.sub(r"(--text:\s*)#[0-9a-fA-F]{3,6}(;)", r"\1#1c1917\2", css_txt)
            applied_notes.append("switched default palette to light theme")

        if css_txt != orig_css:
            with open(css_path, "w", encoding="utf-8") as f:
                f.write(css_txt)
            changed_files.append(css_path)

    # 4. Contact Phone / Email / Address update across all pages
    m_phone = re.search(r"\b(?:phone|number|mobile|call)\s+(?:to|is|as)?\s*([+\d][\d\s\-()]{6,20})", cmd, re.I)
    if m_phone:
        new_phone = m_phone.group(1).strip()
        for html_p in _collect_all_html_paths(folder_path):
            with open(html_p, "r", encoding="utf-8") as f:
                txt = f.read()
            updated = re.sub(r"(<(?:span|strong)[^>]*data-contact-phone[^>]*>)(.*?)(</(?:span|strong)>)", rf"\1{html.escape(new_phone)}\3", txt, flags=re.I)
            if updated != txt:
                with open(html_p, "w", encoding="utf-8") as f:
                    f.write(updated)
                changed_files.append(html_p)
        applied_notes.append(f"updated contact phone number to {new_phone}")

    m_email = re.search(r"\b(?:email|mail)\s+(?:to|is|as)?\s*([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)", cmd, re.I)
    if m_email:
        new_email = m_email.group(1).strip()
        for html_p in _collect_all_html_paths(folder_path):
            with open(html_p, "r", encoding="utf-8") as f:
                txt = f.read()
            updated = re.sub(r"(<(?:span|strong)[^>]*data-contact-email[^>]*>)(.*?)(</(?:span|strong)>)", rf"\1{html.escape(new_email)}\3", txt, flags=re.I)
            if updated != txt:
                with open(html_p, "w", encoding="utf-8") as f:
                    f.write(updated)
                changed_files.append(html_p)
        applied_notes.append(f"updated contact email to {new_email}")

    # 5. Add new item(s) to catalog / menu with auto-collected image
    m_add_item = re.search(
        r"\badd\s+(.+?)(?:\s+(?:item|dish|food|product|service|course|to|in|into|on)\b.*)?$",
        cmd,
        re.I,
    )
    is_non_item_add = any(k in c_low for k in ["login", "register", "order system", "navbar", "footer", "bootstrap", "folder"])
    if m_add_item and not is_non_item_add and ("add " in c_low):
        raw_items_str = re.sub(
            r"\b(?:to|in|into|on)\s+(?:my\s+|the\s+|this\s+)?(?:website|menu|catalog|page|shop|store|restaurant|cafe)\b.*$",
            "",
            m_add_item.group(1),
            flags=re.I,
        ).strip()
        parts = [p.strip() for p in re.split(r",|\band\b", raw_items_str) if p.strip()]
        images_dir = os.path.join(folder_path, "assets", "images")
        os.makedirs(images_dir, exist_ok=True)
        added_names: List[str] = []

        for item_raw in parts[:5]:
            p_m = re.search(r"(\$\s*\d+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?\s*(?:dollars|rs|inr))", item_raw, re.I)
            price_num = re.search(r"\d+(?:\.\d{1,2})?", p_m.group(1)).group(0) if p_m else "12.99"
            price_str = f"${price_num}"
            clean_title = re.sub(r"\$\s*\d+(?:\.\d{1,2})?|\b(?:for|price|at)\b", "", item_raw, flags=re.I).strip().title()
            if len(clean_title) < 2:
                continue
            slot_slug = "custom_" + re.sub(r"[^a-z0-9]+", "_", clean_title.lower()).strip("_")[:24]
            _, img_rel, _ = _collect_single_slot(
                slot_slug,
                f"{clean_title} {profile.get('domain', '')} photography",
                images_dir,
                profile,
                len(added_names) + 3,
                label_override=clean_title,
            )
            desc_txt = f"Freshly prepared {clean_title.lower()} crafted to match {profile['brand']} quality standards."
            card_home = _build_new_card_html(clean_title, "Specials", price_str, desc_txt, img_rel, "")
            card_sub = _build_new_card_html(clean_title, "Specials", price_str, desc_txt, img_rel, "../")

            for html_p in _collect_all_html_paths(folder_path):
                with open(html_p, "r", encoding="utf-8") as f:
                    txt = f.read()
                if 'id="catalogGrid"' in txt:
                    snippet = card_sub if f"{os.sep}pages{os.sep}" in html_p else card_home
                    updated = txt.replace('<div class="row g-4" id="catalogGrid">', f'<div class="row g-4" id="catalogGrid">\n{snippet}', 1)
                    if updated != txt:
                        with open(html_p, "w", encoding="utf-8") as f:
                            f.write(updated)
                        changed_files.append(html_p)
            added_names.append(clean_title)

        if added_names:
            applied_notes.append(f"added {', '.join(added_names)} with optimized images to home and {meta.get('page_label', 'catalog').lower()} pages")

    # 6. Try live AI modification for custom/structural requests if nothing deterministic matched (or AI available)
    if not applied_notes and ai_modify_fn is not None:
        index_p = os.path.join(folder_path, "index.html")
        current_html = open(index_p, "r", encoding="utf-8").read()[:4000] if os.path.isfile(index_p) else ""
        current_css = open(css_path, "r", encoding="utf-8").read()[:3000] if os.path.isfile(css_path) else ""
        ai_updates = ai_modify_fn(
            cmd,
            f"Brand: {profile['brand']}\nCSS excerpt:\n{current_css}\nHTML excerpt:\n{current_html}",
        )
        if ai_updates:
            for rel, content in ai_updates.items():
                clean_rel = rel.replace("\\", "/").lstrip("/")
                target_p = os.path.join(folder_path, clean_rel)
                if os.path.commonpath([os.path.realpath(target_p), os.path.realpath(folder_path)]) == os.path.realpath(folder_path):
                    os.makedirs(os.path.dirname(target_p), exist_ok=True)
                    with open(target_p, "w", encoding="utf-8") as f:
                        f.write(content)
                    changed_files.append(target_p)
            applied_notes.append("applied custom AI website modifications")

    # Update project metadata & index
    meta["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)
    except Exception:
        pass
    record_last_project(folder_path)

    dedup_files = list(dict.fromkeys(changed_files))
    summary = (
        f"I have updated {os.path.basename(folder_path)}: {'; '.join(applied_notes)}."
        if applied_notes
        else f"I opened {os.path.basename(folder_path)} in VS Code, though I couldn't infer a specific offline edit for '{cmd}'."
    )
    return {
        "status": "ok",
        "folder_path": folder_path,
        "files": dedup_files,
        "summary": summary,
        "changed": bool(applied_notes),
    }
