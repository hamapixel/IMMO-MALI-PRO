import {apiFetch} from './sessionEvents';
import type {Method,Branch} from './cashApi';
export type {Page} from './platform';
export type Totals={gross:number;commission:number;charges:number;paid:number};
export type Account=Totals&{pending:number;balance:number;available:number;branch_id:number;branch:string;branch_active:boolean;landlord_id:number;landlord:string;reference:string};
export type Overview={period:Totals;balance:number;available:number;pending:number;debt:number;review:number;review_count:number;branches:Branch[]};
export type Payout={id:number;reference:string;branch:string;branch_id:number;landlord:string;landlord_id:number;amount:number;method:Method;note:string;external_reference:string;state:'pending'|'paid'|'rejected'|'void';created_at:string;paid_at:string|null;decided_at:string|null;decision_reason:string;actor:string};
export type Review={id:number;event_at:string;branch:string;property:string;period:string;gross:number;commission:number;net:number;kind:string;correction:boolean;reference:string;reason:string};
export type Event=Totals&{event_at:string;label:string;reference:string;detail:string;net:number};
export type Expense={id:number;amount:number;note:string;reference:string;date:string};
const base='/api/v1/payouts/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function payoutGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function payoutMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const payoutUrl=(path:string)=>base+path;
