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
  const data=await parse<AuthState>(await fetch(base+'session/',{credentials:'same-origin',cache:'no-store',signal}));
  if(!data||!['anonymous','enroll','mfa','authenticated'].includes(data.state))throw new Error('Réponse de session invalide.');
  if(data.state==='authenticated'&&(!data.user||typeof data.user.id!=='number'||typeof data.user.name!=='string'||!['agency','owner','client','superadmin'].includes(data.user.account_type)))throw new Error('Session invalide.');
  if(data.state==='enroll'&&(typeof data.secret!=='string'||typeof data.qr!=='string'))throw new Error('Session invalide.');
  return data;
}
export async function post<T>(path:string,data:object):Promise<T>{
  const token=await parse<{csrfToken:string}>(await fetch(base+'csrf/',{credentials:'same-origin',cache:'no-store'}));
  return parse(await fetch(base+path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':token.csrfToken},body:JSON.stringify(data),cache:'no-store'}));
}
