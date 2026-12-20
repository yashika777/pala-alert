const translations = {
  en: {
    greeting: "Good evening",
    plan: "Tonight's Plan",
    safe: "SAFE",
    watch: "WATCH",
    danger: "DANGER",
    loading: "Loading your farm and weather information...",
    noFields: "No registered fields found."
  },
  hi: {
    greeting: "शुभ संध्या",
    plan: "आज रात की योजना",
    safe: "सुरक्षित",
    watch: "सावधान रहें",
    danger: "खतरा",
    loading: "खेत और मौसम की जानकारी लोड हो रही है...",
    noFields: "कोई पंजीकृत खेत नहीं मिला।"
  }
};

export function translate(key, language = "en") {
  return translations[language]?.[key] ?? translations.en[key] ?? key;
}