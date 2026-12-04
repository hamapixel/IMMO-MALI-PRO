import {apiFetch} from './sessionEvents';
import type {Page} from './platform';
export type {Page};
export type Branch={id:number;name:string;city:string;address:string;is_main:boolean;active:boolean};
export type Unit={id:number;reference:string;name:string;kind:string;status:string;rent_xof:number;sale_xof:number;area_m2:number|null;description:string;bedrooms?:number|null;living_rooms?:number|null;bathroom_location?:string;bathroom_access?:string};
export type Property=Unit&{branch:Branch;region:string;city:string;commune:string;district:string;landmark:string;latitude:string|null;longitude:string|null;container:boolean;unit_count:number;photos:number[]};
export type Context={branches:Branch[];owner:boolean;members?:{id:number;name:string}[];usage?:{max_agencies:number;max_properties:number}};
const root='/api/v1/properties/';
async function parse<T>(r:Response):Promise<T>{if(r.status===204)return undefined as T;let d:unknown;try{d=await r.json();}catch{throw new Error('Service indisponible.');}if(!r.ok){const detail=typeof d==='object'&&d!==null&&'detail'in d?d.detail:d;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Vérifiez les champs et les droits d’accès.');}return d as T;}
const object=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
const integer=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v);
const branch=(v:unknown):boolean=>object(v)&&integer(v.id)&&typeof v.name==='string'&&typeof v.active==='boolean';
const unit=(v:unknown):boolean=>object(v)&&integer(v.id)&&typeof v.name==='string'&&typeof v.reference==='string'&&typeof v.kind==='string'&&typeof v.status==='string'&&integer(v.rent_xof)&&integer(v.sale_xof);
const property=(v:unknown):boolean=>unit(v)&&object(v)&&branch(v.branch)&&Array.isArray(v.photos)&&v.photos.every(integer)&&typeof v.container==='boolean'&&integer(v.unit_count);
export function validatePropertyRead(path:string,data:unknown):void{
 const [, ...parts]=path.split('?')[0].split('/').filter(Boolean);
 let valid=true;
 const page=(check:(v:unknown)=>boolean)=>object(data)&&Array.isArray(data.items)&&data.items.every(check)&&integer(data.count)&&integer(data.page)&&integer(data.pages);
 if(!parts.length)valid=page(property);
 else if(parts[0]==='context')valid=object(data)&&Array.isArray(data.branches)&&data.branches.every(branch)&&typeof data.owner==='boolean'&&(data.members===undefined||Array.isArray(data.members));
 else if(parts.length===1&&parts[0]==='branches')valid=page(branch);
 else if(parts.at(-1)==='assign')valid=object(data)&&Array.isArray(data.member_ids)&&data.member_ids.every(integer);
 else if(parts.length===1&&/^\d+$/.test(parts[0]))valid=property(data);
 else if(parts.length===2&&parts[1]==='units')valid=page(unit);
 if(!valid)throw new Error('Le serveur a renvoyé des données de patrimoine inattendues. Actualisez la rubrique. Si le problème persiste, actualisez l’application.');
}
export async function propertyGet<T>(path:string,signal?:AbortSignal){
 const data=await parse<T>(await apiFetch(root+path,{credentials:'same-origin',cache:'no-store',signal}));
 validatePropertyRead(path,data);
 return data;
}
export async function propertyMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'){const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));const multipart=data instanceof FormData;const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};if(!multipart)headers['Content-Type']='application/json';return parse<T>(await apiFetch(root+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));}
export const photoUrl=(base:string,id:number)=>root+base+'photos/'+id+'/';
export const kinds:Record<string,string>={villa:'Villa',house:'Maison',building:'Immeuble',compound:'Concession',apartment:'Appartement',room:'Chambre',shop:'Boutique',warehouse:'Magasin',office:'Bureau'};
export const states:Record<string,string>={available:'Disponible',occupied:'Occupé',maintenance:'En travaux',inactive:'Indisponible',sale_locked:'Sous contrat de vente',sold:'Vendu'};
