import {apiFetch} from './sessionEvents';
export type {Page} from './platform';
export type Kind='task'|'prospect'|'visit'|'maintenance';
export type Choice={id:number;label:string};
export type Context={branches:Choice[];self_id:number;owner:boolean};
export type Work={id:number;reference:string;kind:Kind;title:string;description:string;branch_id:number;branch:string;property_id:number|null;property:string;unit_id:number|null;unit:string;assignee_id:number|null;assignee:string;provider_id:number|null;provider:string;prospect_id:number|null;prospect:string;client_id:number|null;client_reference:string;conversion_role:string;contact_first_name:string;contact_last_name:string;phone:string;email:string;interest:string;budget_xof:number;estimate_xof:number;actual_xof:number;priority:string;state:string;state_label:string;due_at:string|null;result:string;created_at:string;updated_at:string;closed_at:string|null};
export type Overview={total:number;counts:Record<string,number>;overdue:number;done:number;actual_xof:number};
export type Provider={id:number;name:string;trade:string;phone:string;active:boolean};
export type Evidence={id:number;label:string;mime:string;size:number;created_at:string};
export type Performance={id:number|null;name:string;total:number;done:number;overdue:number};
export type Expense={id:number;reference:string;amount:number;state:string;note:string};
const base='/api/v1/operations/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function opsGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function opsMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const opsUrl=(path:string)=>base+path;
