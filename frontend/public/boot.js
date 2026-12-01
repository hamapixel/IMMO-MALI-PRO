/* Runs even when the React bundle fails to load. No private data or automatic reload. */
(function(){
  function fallback(){
    var message=document.getElementById('immo-boot-message');
    if(message)message.textContent='Le démarrage prend plus de temps que prévu. Vérifiez la connexion et réessayez.';
  }
  window.setTimeout(fallback,12000);
  window.addEventListener('error',function(event){if(document.getElementById('immo-boot')&&event.target instanceof HTMLScriptElement)fallback();},true);
})();
