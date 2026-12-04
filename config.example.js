// Kopiere diese Datei zu "config.js" und trage deine Firebase-Werte ein.
// Diese Werte sind nicht geheim: Firebase schützt die Daten über die Regeln in firestore.rules.
window.KLASSENTAFEL_CONFIG = {
  lehrerEmail: "deine.adresse@schule.de",   // dieselbe Adresse wie in firestore.rules
  firebase: {
    apiKey: "…",
    authDomain: "…firebaseapp.com",
    projectId: "…",
    storageBucket: "…appspot.com",
    messagingSenderId: "…",
    appId: "…"
  }
};
