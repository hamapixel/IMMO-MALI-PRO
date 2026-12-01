export const SESSION_CHECK_EVENT='immo:verify-session';

// A denied API request is a signal to verify the session, not proof of expiry.
// Never replay a financial mutation or automatically sign out on a 403.
export async function apiFetch(input:RequestInfo|URL,init?:RequestInit):Promise<Response>{
 try{
  const response=await fetch(input,init);
  if(response.status===401||response.status===403||response.status>=500){
   if(!init?.signal?.aborted)window.dispatchEvent(new Event(SESSION_CHECK_EVENT));
  }
  return response;
 }catch(error){
  if(!init?.signal?.aborted&&!(error instanceof DOMException&&error.name==='AbortError'))window.dispatchEvent(new Event(SESSION_CHECK_EVENT));
  throw error;
 }
}
