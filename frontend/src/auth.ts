export type AccountType = 'agency' | 'owner' | 'client';
export type User = {id:number; name:string; account_type:AccountType|'superadmin'; mfa_enabled:boolean};
export type AuthState =
  | {state:'anonymous'}
  | {state:'enroll';secret:string;qr:string}
  | {state:'mfa'}
  | {state:'authenticated';user:User;recovery_codes?:string[]};
const base='/api/v1/auth/';
async function parse<T>(response:Response):Promise<T>{
  let value:unknown;
  try {value=await response.json();} catch {throw new Error('Service indisponible. Réessayez.');}
  if(!response.ok)throw new Error(typeof value==='object'&&value!==null&&'detail' in value&&typeof value.detail==='string'?value.detail:'Opération impossible.');
  return value as T;
}
export async function session(signal?:AbortSignal):Promise<AuthState>{
  return parse(await fetch(base+'session/',{credentials:'same-origin',cache:'no-store',signal}));
}
export async function post<T>(path:string,data:object):Promise<T>{
  const token=await parse<{csrfToken:string}>(await fetch(base+'csrf/',{credentials:'same-origin',cache:'no-store'}));
  return parse(await fetch(base+path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':token.csrfToken},body:JSON.stringify(data),cache:'no-store'}));
}
