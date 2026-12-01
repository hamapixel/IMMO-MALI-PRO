import DocumentPreview from './DocumentPreview';
import AuthPage from './AuthPage';
import {Suspense} from 'react';
import {lazyScreen} from './lazyScreen';
import {DeviceProvider} from './DeviceControls';
import {AppErrorBoundary,AppLoading} from './AppStatus';
const PricingPage=lazyScreen(()=>import('./PricingPage'));
const MarketplacePage=lazyScreen(()=>import('./MarketplacePage'));
export default function App(){return <AppErrorBoundary full><DeviceProvider><DocumentPreview>{/^\/annonces(?:\/|$)/.test(location.pathname)?<Suspense fallback={<AppLoading full label="Chargement des annonces…"/>}><MarketplacePage/></Suspense>:location.pathname.replace(/\/$/,'')==='/tarifs'?<Suspense fallback={<AppLoading full label="Chargement des offres…"/>}><PricingPage/></Suspense>:<AuthPage/>}</DocumentPreview></DeviceProvider></AppErrorBoundary>;}
