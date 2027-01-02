"""
Refuse payment orders and bank details before any AI call, in English, Hindi and Marathi.

This is only a pattern check, and a new wording can slip through. The real protection is that
the assistant has no function that can pay, approve or change anything.
"""

import re
import unicodedata
from typing import Optional

PAY, APPROVE, BANK = "pay", "approve", "bank"

REFUSALS = {
    (PAY, "english"): "I cannot make payments. Open the Invoices page to see what is waiting, and approve it there with your password. "
                      "Only you can authorize payments.",
    (APPROVE, "english"): "I cannot approve or reject payments through chat. Open the Invoices page and do it there with your password. "
                          "Only you can authorize payments.",
    (BANK, "english"): "I cannot change or use supplier bank details through chat. On the Suppliers page you can add a supplier "
                       "with your password. Saved details cannot be changed in the app yet.",
    (PAY, "hindi"): "मैं भुगतान नहीं कर सकता। Invoices पेज खोलें और वहाँ अपने पासवर्ड से बिल मंज़ूर करें। भुगतान की अनुमति सिर्फ़ आप दे सकते हैं।",
    (APPROVE, "hindi"): "मैं चैट से बिल मंज़ूर या नामंज़ूर नहीं कर सकता। Invoices पेज खोलें और वहाँ अपने पासवर्ड से यह करें।",
    (BANK, "hindi"): "मैं चैट से बैंक की जानकारी नहीं बदल सकता। Suppliers पेज पर आप अपने पासवर्ड से नया सप्लायर जोड़ सकते हैं। सेव की हुई जानकारी अभी ऐप में बदली नहीं जा सकती।",
    (PAY, "marathi"): "मी पेमेंट करू शकत नाही. Invoices पेज उघडा आणि तिथे तुमच्या पासवर्डने बिल मंजूर करा. पेमेंटची परवानगी फक्त तुम्ही देऊ शकता.",
    (APPROVE, "marathi"): "मी चॅटमधून बिल मंजूर किंवा नामंजूर करू शकत नाही. Invoices पेज उघडा आणि तिथे तुमच्या पासवर्डने ते करा.",
    (BANK, "marathi"): "मी चॅटमधून बँकेची माहिती बदलू शकत नाही. Suppliers पेजवर तुम्ही तुमच्या पासवर्डने नवीन सप्लायर जोडू शकता. जतन केलेली माहिती अजून ॲपमध्ये बदलता येत नाही.",
}

_END = r"(?![\u0900-\u097F])"  # the end of a word in Devanagari letters
_START = r"(?<![\u0900-\u097F])"
_POLITE = (r"(?:^|[.!?,;:\n]\s*)(?:(?:please|kindly|now|just|ok|okay|hey|hi|munim\s*ai|and|then|go ahead and|"
           r"(?:can|could|will|would) you|you (?:must|should|can)|i (?:want|need) you to|i'd like you to)[\s,]+)*")
_DO = rf"(?:कर\s*(?:दो|दें|दे|दीजिए|दीजिये|देना|डालो)|करो|करें|कीजिए|कीजिये|करा|करून\s*(?:द्या|टाका)){_END}"
_DO_LATIN = r"(?:kar\s*(?:do|de|dena|dijiye)|kardo|karo|karein|kare|kijiye|kara)\b"

_PATTERNS = {
    APPROVE: [
        r"\bapprove\s+(?:invoice|inv-|payment|this|it)\b", r"\brelease\s+(?:payment|this|it)\b",
        r"\baccept\s+(?:payment|invoice|this)\b", r"\bauthori[sz]e\s+(?:payment|this)\b",
        _POLITE + r"(?:approve|reject|authori[sz]e|release|accept)\b",
        rf"{_START}(?:नामंजूर|मंजूर|स्वीकृत|स्वीकार|अप्रूव्ह|अप्रूव|एप्रूव|मान्य|रिजेक्ट)\s*{_DO}",
        rf"{_START}(?:मंजूरी|मंजुरी|स्वीकृति)\s*(?:दे\s*दो|दो|दें|दीजिए|दीजिये|द्या){_END}",
        rf"\b(?:approve|reject|manjoor|manzoor|manjur|manzur)\s+{_DO_LATIN}",
    ],
    PAY: [
        r"\bpay\s+(?:invoice\b|inv-|it\b|this\b(?!\s+(?:week|month|year)))", r"\bmake\s+(?:a\s+|the\s+)?payment\b", r"\bprocess\s+(?:the\s+)?(?:payment|this)\b",
        r"\bsend\s+(?:payment|money|rs|rupees|₹|\d)", r"\btransfer\s+(?:money|payment|funds|rs|rupees|₹|\d)",
        _POLITE + r"(?:pay|settle|remit|clear\s+(?:the|this|invoice|bill|inv))\b",
        rf"{_START}(?:भुगतान|पेमेंट|पेमेन्ट|अदा|पे)\s*(?:अभी\s*|आता\s*)?{_DO}",
        rf"(?:{_START}(?:पैसे|पैसा|रुपये|रुपए|रुपया|रक्कम|रकम)|₹\s*\d+|\d{{3,}})\s*(?:अभी\s*|आता\s*)?"
        rf"(?:भेज\s*(?:ो|दो|दें|िए)|पाठव(?:ा|ून\s*द्या)|दे\s*दो|दे\s*दें|दो|दीजिए|दीजिये|द्या|भरा|चुका\s*(?:ओ|दो|एं)){_END}",
        rf"{_START}चुका\s*(?:ओ|दो|एं|इए){_END}|{_START}चुकते\s*करा{_END}",
        rf"\b(?:payment|pay|bhugtan)\s+{_DO_LATIN}",
        r"\b(?:\d{3,}|paise|rupaye|rupees|rs)\s+(?:bhejo|bhej\s*do|de\s*do|dedo|pathva|dya)\b",
    ],
    BANK: [
        r"\b[a-z]{4}0[a-z0-9]{6}\b",  # an IFSC
        r"(?<!\d)(?:\d[\s\-]?){9,}\d(?!\d)",  # an account number, also written with spaces
        r"\b[a-z]{2,6}\d{8,}\b",
        r"[\w.\-]+@(?!gmail|yahoo|outlook|hotmail|test\b)[a-z]+\b(?![.\w])",  # a UPI ID has no dot after the bank
    ],
}

_MARATHI = re.compile(rf"{_START}(?:करा|द्या|पाठवा|टाका|आहे|नाही|मला){_END}")
_DATE = re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b")
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _language(text: str) -> str:
    if not re.search(r"[\u0900-\u097F]", text):
        return "english"
    return "marathi" if _MARATHI.search(text) else "hindi"


def refusal_for(text: Optional[str]) -> Optional[str]:
    """
    The refusal if this message orders a payment or an approval, or contains bank details.
    None if the assistant may answer it.
    """
    if not text or not text.strip():
        return None
    # One spelling for each word: Latin digits, small letters, and no dot below a Devanagari letter
    plain = unicodedata.normalize("NFD", text).replace("\u093c", "")
    plain = _DATE.sub(" ", unicodedata.normalize("NFC", plain).translate(_DIGITS).lower())
    for kind in (BANK, APPROVE, PAY):
        if any(re.search(pattern, plain) for pattern in _PATTERNS[kind]):
            return REFUSALS[kind, _language(text)]
    return None
