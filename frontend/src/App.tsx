import AuthPage from './AuthPage';
import {Suspense} from 'react';
import {lazyScreen} from './lazyScreen';
import {DeviceProvider} from './DeviceControls';
import {AppErrorBoundary,AppLoading} from './AppStatus';
const PricingPage=lazyScreen(()=>import('./PricingPage'));
export default function App(){return <AppErrorBoundary full><DeviceProvider>{location.pathname.replace(/\/$/,'')==='/tarifs'?<Suspense fallback={<AppLoading full label="Chargement des offres…"/>}><PricingPage/></Suspense>:<AuthPage/>}</DeviceProvider></AppErrorBoundary>;}
