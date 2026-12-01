import {apiFetch} from './sessionEvents';
export type {Page} from './platform';
export type LeaseInfo={id:number;reference:string;tenant:string;property:string;unit:string|null;phone:string;status:'active'|'ended';rent:number;deposit_planned:number;advance_planned:number};
export type Account=LeaseInfo&{deposit_received:number;deposit_balance:number;deposit_remaining:number;advance_received:number;advance_applied:number;advance_refunded:number;advance_balance:number};
export type Due={id:number;lease:LeaseInfo;period:string;due_on:string;amount:number;paid:number;remaining:number;advance_balance:number;status:'paid'|'partial'|'unpaid';late:boolean};
export type Kind='rent'|'deposit'|'advance'|'apply'|'refund_deposit'|'retain_deposit'|'refund_advance';
export const kinds:Record<Kind,string>={rent:'Loyer',deposit:'Caution',advance:'Avance sur loyer',apply:'Imputer une avance',refund_deposit:'Restituer la caution',retain_deposit:'Retenir la caution',refund_advance:'Restituer une avance'};
export const methods:Record<string,string>={cash:'Espèces',om:'Orange Money',moov:'Moov Money',bank:'Virement bancaire',internal:'Interne'};
export type Operation={id:number;reference:string;lease:LeaseInfo;due_id:number|null;period:string|null;kind:Kind;method:string;amount:number;note:string;external_reference:string;created_at:string;actor:string;voided_at:string|null;void_reason:string};
export type Summary={expected:number;paid:number;remaining:number;late:number};
const base='/api/v1/rentals/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function rentGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function rentMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const receiptUrl=(path:string)=>base+path;
