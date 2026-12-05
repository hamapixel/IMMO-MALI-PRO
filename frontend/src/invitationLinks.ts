// Keep the private invitation token in a fragment: it is not sent in HTTP URLs.
export function invitationToken(value:string):string {
 const raw=value.trim();
 if(/^[A-Za-z0-9_-]{30,100}$/.test(raw))return raw;
 try{
  const url=new URL(raw);
  if(url.origin!==location.origin||url.pathname!=='/'||url.search||!url.hash.startsWith('#invite='))return '';
  const token=url.hash.slice(8);
  return /^[A-Za-z0-9_-]{30,100}$/.test(token)?token:'';
 }catch{return '';}
}
export function invitationLink(token:string):string {
 return location.origin+'/#invite='+token;
}
export function currentInvitation():string {
 return location.hash.startsWith('#invite=')?invitationToken(location.href):'';
}
export function clearInvitation(token:string){
 if(currentInvitation()===token)history.replaceState(history.state,'',location.pathname+location.search);
}
