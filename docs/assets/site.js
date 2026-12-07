
document.querySelectorAll('[data-copy]').forEach(button=>{
  const code=document.getElementById(button.dataset.copy);
  if(!code||!navigator.clipboard||!window.isSecureContext)return;
  button.hidden=false;
  button.addEventListener('click',async()=>{
    try{await navigator.clipboard.writeText(code.textContent);button.textContent=button.dataset.done;}
    catch{button.textContent=button.dataset.error;}
  });
});
