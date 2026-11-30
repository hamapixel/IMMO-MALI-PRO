import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);

if('serviceWorker' in navigator&&window.isSecureContext){
 const register=()=>{void navigator.serviceWorker.register('/sw.js').catch(error=>console.warn('PWA registration failed',error));};
 if(document.readyState==='complete')register();else window.addEventListener('load',register,{once:true});
}
