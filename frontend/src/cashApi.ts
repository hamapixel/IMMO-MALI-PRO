import {apiFetch} from './sessionEvents';
export type {Page} from './platform';
export const accounts={cash:'Espèces',om:'Orange Money',moov:'Moov Money',bank:'Banque'} as const;
export type Method=keyof typeof accounts;
export const categories={other_income:'Recettes diverses',maintenance:'Entretien / travaux',utilities:'Eau / électricité',transport:'Transport',office:'Fournitures',salary:'Personnel',tax:'Taxes / frais',other_expense:'Autres dépenses',transfer:'Transfert interne',opening:'Fonds initial'} as const;
export type Category=keyof typeof categories;
export type Kind='income'|'expense'|'transfer'|'opening';
export const kinds:Record<Kind,string>={income:'Recette diverse',expense:'Dépense',transfer:'Transfert interne',opening:'Fonds initial'};
export type Branch={id:number;name:string;active:boolean};
export type Day={branch_id:number;branch:string;day:string;state:'open'|'closed'|'not_open';expected:number;opening_count?:number;opening_expected?:number;opening_difference?:number;opening_reason?:string;closing_count?:number|null;closing_difference?:number|null;closing_reason?:string;opened_at?:string;closed_at?:string|null;opened_by?:string;closed_by?:string};
export type Overview={initial:number;closing:number;current:number;inflows:number;outflows:number;net:number;transfers_net:number;opening_net:number;breakdown:{category:string;label:string;net:number}[];branches:Branch[];days:Day[];accounts:{method:Method;label:string;balance:number;opening:number;closing:number}[]};
export type Entry={id:number;branch:string;method:Method;amount:number;category:string;label:string;reference:string;event_at:string;actor:string;note:string;correction:boolean;source:'manual'|'rental'|'payout'|'sale';property:string};
export type Manual={id:number;reference:string;branch:string;kind:Kind;method:Method;destination:Method|'';amount:number;category:Category;note:string;external_reference:string;state:'pending'|'posted'|'void'|'rejected';actor:string;created_at:string;decision_reason:string;decided_at:string|null};
const base='/api/v1/cash/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et vos droits.');}return d as T;}
export async function cashGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function cashMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const reportUrl=(path:string)=>base+path;
