/* Check Fact page initialization */

document.addEventListener("DOMContentLoaded", function () {
  "use strict";

  window.FactMatchVerify.init({
    searchSource: "Check Fact",
    sampleClaims: {
      English: "The Election Commission of India uses Electronic Voting Machines that are standalone devices not connected to the internet or Bluetooth.",
      Hindi: "आयुष्मान भारत योजना के तहत हर परिवार को सालाना 5 लाख रुपये तक का मुफ्त इलाज सूचीबद्ध अस्पतालों में मिलता है।",
      Gujarati: "UPI દ્વારા 2000 રૂપિયાથી વધુ ટ્રાન્સફર કરવા પર સામાન્ય ગ્રાહકોને 18 ટકા GST ચાર્જ લાગશે.",
      Hinglish: "Government sabhi students ko free laptop de rahi hai bas is WhatsApp link par register karo.",
    },
  });
});
