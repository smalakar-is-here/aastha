"""Hospital gazetteer: canonical name -> aliases (English, Bangla, short forms).

Extend this list as real documents are collected. Matching is fuzzy (rapidfuzz).
"""
HOSPITALS: dict[str, list[str]] = {
    "Dhaka Medical College Hospital": ["dmch", "dhaka medical", "ঢাকা মেডিকেল কলেজ হাসপাতাল", "ঢাকা মেডিকেল"],
    "Bangabandhu Sheikh Mujib Medical University": ["bsmmu", "pg hospital", "বঙ্গবন্ধু শেখ মুজিব মেডিকেল বিশ্ববিদ্যালয়", "পিজি হাসপাতাল"],
    "National Institute of Cancer Research and Hospital": ["nicrh", "national cancer hospital", "জাতীয় ক্যান্সার গবেষণা ইনস্টিটিউট ও হাসপাতাল", "ক্যান্সার হাসপাতাল"],
    "National Institute of Kidney Diseases and Urology": ["nikdu", "kidney hospital", "জাতীয় কিডনি রোগ ও ইউরোলজি ইনস্টিটিউট", "কিডনি হাসপাতাল"],
    "National Heart Foundation Hospital": ["heart foundation", "ন্যাশনাল হার্ট ফাউন্ডেশন হাসপাতাল", "হার্ট ফাউন্ডেশন"],
    "National Institute of Cardiovascular Diseases": ["nicvd", "জাতীয় হৃদরোগ ইনস্টিটিউট", "হৃদরোগ ইনস্টিটিউট"],
    "Square Hospital": ["square hospitals", "স্কয়ার হাসপাতাল"],
    "United Hospital": ["united hospital limited", "ইউনাইটেড হাসপাতাল"],
    "Evercare Hospital Dhaka": ["evercare", "apollo hospital dhaka", "এভারকেয়ার হাসপাতাল"],
    "Labaid Specialized Hospital": ["labaid", "ল্যাবএইড হাসপাতাল", "ল্যাবএইড"],
    "Ibn Sina Hospital": ["ibn sina", "ইবনে সিনা হাসপাতাল"],
    "Popular Medical College Hospital": ["popular hospital", "পপুলার মেডিকেল কলেজ হাসপাতাল"],
    "Chittagong Medical College Hospital": ["cmch", "chattogram medical", "চট্টগ্রাম মেডিকেল কলেজ হাসপাতাল", "চমেক"],
    "Rajshahi Medical College Hospital": ["rmch", "rajshahi medical", "রাজশাহী মেডিকেল কলেজ হাসপাতাল", "রামেক"],
    "Sylhet MAG Osmani Medical College Hospital": ["osmani medical", "somch", "সিলেট এম এ জি ওসমানী মেডিকেল কলেজ হাসপাতাল", "ওসমানী মেডিকেল"],
    "Khulna Medical College Hospital": ["kmch", "khulna medical", "খুলনা মেডিকেল কলেজ হাসপাতাল"],
    "Mymensingh Medical College Hospital": ["mmch", "mymensingh medical", "ময়মনসিংহ মেডিকেল কলেজ হাসপাতাল"],
    "Sher-e-Bangla Medical College Hospital": ["sbmch", "barishal medical", "শের-ই-বাংলা মেডিকেল কলেজ হাসপাতাল"],
    "Shaheed Suhrawardy Medical College Hospital": ["shsmch", "suhrawardy hospital", "শহীদ সোহরাওয়ার্দী মেডিকেল কলেজ হাসপাতাল"],
    "Dhaka Shishu Hospital": ["shishu hospital", "children hospital dhaka", "ঢাকা শিশু হাসপাতাল", "শিশু হাসপাতাল"],
    "Bangladesh Specialized Hospital": ["bsh", "বাংলাদেশ স্পেশালাইজড হাসপাতাল"],
    "Green Life Medical College Hospital": ["green life", "গ্রীন লাইফ মেডিকেল কলেজ হাসপাতাল"],
    "Anwer Khan Modern Medical College Hospital": ["anwer khan modern", "আনোয়ার খান মডার্ন মেডিকেল কলেজ হাসপাতাল"],
    "Delta Medical College Hospital": ["delta hospital", "ডেল্টা মেডিকেল কলেজ হাসপাতাল"],
}

DIAGNOSES: dict[str, list[str]] = {
    "chronic kidney disease": ["ckd", "kidney failure", "renal failure", "কিডনি বিকল", "কিডনি রোগ", "কিডনি ফেইলিউর", "dialysis", "ডায়ালাইসিস", "kidney transplant", "কিডনি প্রতিস্থাপন"],
    "cancer": ["carcinoma", "tumor", "tumour", "leukemia", "lymphoma", "ক্যান্সার", "টিউমার", "ব্লাড ক্যান্সার", "chemotherapy", "কেমোথেরাপি"],
    "heart disease": ["cardiac", "heart block", "bypass", "cabg", "angioplasty", "হৃদরোগ", "হার্টের", "বাইপাস", "রিং"],
    "thalassemia": ["থ্যালাসেমিয়া", "blood transfusion", "রক্ত সঞ্চালন"],
    "liver disease": ["cirrhosis", "hepatitis", "liver transplant", "লিভার", "লিভার সিরোসিস"],
    "accident injury": ["fracture", "road accident", "head injury", "দুর্ঘটনা", "সড়ক দুর্ঘটনা", "হাড় ভাঙা"],
    "brain disease": ["stroke", "brain tumor", "brain hemorrhage", "স্ট্রোক", "ব্রেইন টিউমার", "মস্তিষ্কে রক্তক্ষরণ"],
    "burn injury": ["burn", "পুড়ে", "অগ্নিদগ্ধ"],
}
