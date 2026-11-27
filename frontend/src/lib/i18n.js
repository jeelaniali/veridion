// Applicant-facing prompts for the live check. English is always shown alongside.
export const LANGS = [
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'हिन्दी' },
  { code: 'ta', label: 'தமிழ்' },
];

const T = {
  neutral: {
    en: 'Look straight at the camera',
    hi: 'सीधे कैमरे की ओर देखें',
    ta: 'கேமராவை நேராகப் பாருங்கள்',
  },
  flash: {
    en: 'Hold still while the screen changes colour',
    hi: 'स्क्रीन का रंग बदलते समय स्थिर रहें',
    ta: 'திரை நிறம் மாறும்போது அசையாமல் இருங்கள்',
  },
  turn_left: {
    en: 'Turn your head to the left',
    hi: 'अपना सिर बाईं ओर घुमाएँ',
    ta: 'உங்கள் தலையை இடது பக்கம் திருப்புங்கள்',
  },
  turn_right: {
    en: 'Turn your head to the right',
    hi: 'अपना सिर दाईं ओर घुमाएँ',
    ta: 'உங்கள் தலையை வலது பக்கம் திருப்புங்கள்',
  },
  speak: {
    en: 'Say these numbers aloud',
    hi: 'ये अंक ज़ोर से बोलें',
    ta: 'இந்த எண்களை சத்தமாகச் சொல்லுங்கள்',
  },
  next_speak: {
    en: 'Next, say these numbers aloud',
    hi: 'इसके बाद, ये अंक ज़ोर से बोलें',
    ta: 'அடுத்து, இந்த எண்களை சத்தமாகச் சொல்லுங்கள்',
  },
  checking: {
    en: 'Checking your video',
    hi: 'आपका वीडियो जाँचा जा रहा है',
    ta: 'உங்கள் வீடியோ சரிபார்க்கப்படுகிறது',
  },
};

export function t(key, lang) {
  const row = T[key] || {};
  return row[lang] || row.en || key;
}

const DIGITS = {
  en: ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'],
  hi: ['शून्य', 'एक', 'दो', 'तीन', 'चार', 'पाँच', 'छह', 'सात', 'आठ', 'नौ'],
  ta: ['பூஜ்ஜியம்', 'ஒன்று', 'இரண்டு', 'மூன்று', 'நான்கு', 'ஐந்து', 'ஆறு', 'ஏழு', 'எட்டு', 'ஒன்பது'],
};

export function digitWords(digits, lang) {
  return (digits || []).map((d) => (DIGITS[lang] || DIGITS.en)[d] ?? String(d));
}
