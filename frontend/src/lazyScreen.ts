import {lazy,type ComponentType} from 'react';

// A rejected dynamic import is cached by React.lazy. A deliberate reload is
// safer than endlessly remounting a rejected module after a new deployment.
export class ScreenLoadError extends Error {
 constructor(cause:unknown){super('Unable to load application screen',{cause});this.name='ScreenLoadError';}
}
export function lazyScreen<T extends ComponentType<any>>(load:()=>Promise<{default:T}>){
 return lazy(async()=>{try{return await load();}catch(error){throw new ScreenLoadError(error);}});
}
