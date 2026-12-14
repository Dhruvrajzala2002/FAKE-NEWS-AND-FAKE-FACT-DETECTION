/* Check News page initialization */

document.addEventListener("DOMContentLoaded", function () {
  "use strict";

  window.FactMatchVerify.init({
    searchSource: "Check News",
    sampleClaims: {
      English: "RBI has announced that Rs 500 notes without the star symbol will be discontinued from next month.",
      Hindi: "आरबीआई ने ऐलान किया है कि 500 रुपये के जिन नोटों पर स्टार का निशान नहीं है वे अगले महीने से बंद हो जाएंगे।",
      Gujarati: "આરબીઆઈએ જાહેરાત કરી છે કે સ્ટાર ચિહ્ન વગરની 500 રૂપિયાની નોટો આવતા મહિનાથી બંધ થઈ જશે.",
      Hinglish: "RBI ne bola hai ki bina star wali 500 ki note agle mahine se band ho jayegi aur nakli maani jayegi.",
    },
  });
});
