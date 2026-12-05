import {apiFetch} from './sessionEvents';
export type Page<T>={items:T[];count:number;page:number;pages:number};
export type Person={id:number;name:string;email:string;phone:string|null;kind:string;active:boolean;protected:boolean;mfa:boolean;created_at:string};
export const limitLabels={"max_agencies":"Agences / succursales","max_agents":"Collaborateurs actifs et invitations","max_properties":"Biens immobiliers","max_listings":"Annonces actives","max_roles":"Rôles (4 profils inclus)","max_parcels":"Parcelles","max_lots":"Lots","max_clients":"Clients","max_contracts":"Contrats","max_templates":"Modèles de contrats","max_documents":"Documents métier","max_leases":"Contrats de location","max_social_housing":"Logements sociaux","max_rent_to_own":"Contrats location-vente"};
export type PlanLimits=Record<keyof typeof limitLabels,number|null>;
export const limitKeys=Object.keys(limitLabels) as (keyof PlanLimits)[];
export type Plan={id:number;name:string;monthly_xof:number;annual_xof:number|null;pricing_kind:'paid'|'free'|'quote';published:boolean;trial_days:number;active:boolean;modules:string[]}&PlanLimits;
export type PlanAccess={subscription:Subscription|null;effective_plan:Plan|null;used_agents:number;used_roles:number;usage?:Partial<PlanLimits>};
export type Subscription={remaining_paid_xof?:number|null;plan_id:number;plan_name:string;billing?:'monthly'|'annual'|null;starts_on:string;ends_on:string;status:string;plan:Plan};
export type Org={id:string;name:string;kind:string;active:boolean;created_at:string;verification:string;founder:Person;subscription:Subscription|null};
export type Evidence={id:number;label:string;size:number;created_at:string};
export type Dossier={status:string;address:string;reference:string;reason:string;submitted_at?:string;reviewed_at?:string;documents:Evidence[]};
export type OrgDetail=Org&{dossier:Dossier|null};
export type Stats={agencies:number;owners:number;users:number;active_organizations:number;pending:number;verified:number;subscriptions:number;signups:{date:string;count:number}[]};
export type Audit={id:number;actor:string;action:string;target:string;details:Record<string,unknown>;created_at:string};
const base='/api/v1/platform/';
async function parse<T>(r:Response):Promise<T>{
 if(r.status===204)return undefined as T;
 let data:unknown;
 try{data=await r.json();}catch{throw new Error('Service indisponible.');}
 if(!r.ok){const detail=typeof data==='object'&&data!==null&&'detail' in data?data.detail:data;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.join(' '):'Opération refusée ou données invalides.');}
 return data as T;
}
export async function platformGet<T>(path:string,signal?:AbortSignal):Promise<T>{
 return parse(await apiFetch(base+path,{credentials:'same-origin',cache:'no-store',signal}));
}
export async function platformMutate<T>(path:string,data:object,method:'POST'|'PATCH'|'DELETE'='POST'):Promise<T>{
 const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));
 const multipart=data instanceof FormData;
 const headers:Record<string,string>={'X-CSRFToken':csrf.csrfToken};
 if(!multipart)headers['Content-Type']='application/json';
 return parse(await apiFetch(base+path,{method,credentials:'same-origin',cache:'no-store',headers,body:multipart?data:JSON.stringify(data)}));
}
export const documentUrl=(path:string)=>base+path;
export const statusLabel=(status:string)=>(({draft:'À compléter',submitted:'À vérifier',approved:'Vérifié',rejected:'À corriger',active:'Actif',expired:'Expiré',scheduled:'Programmé'} as Record<string,string>)[status]??status);
export const money=(value:number)=>new Intl.NumberFormat('fr-FR',{maximumFractionDigits:0}).format(value)+' FCFA';

export const planPrice=(p:Plan,period:'monthly'|'annual'='monthly')=>p.pricing_kind==='quote'?'Sur devis':p.pricing_kind==='free'?'Gratuit':period==='annual'?(p.annual_xof===null?'Non proposé':money(p.annual_xof)+' / an'):money(p.monthly_xof)+' / mois';
