import AuthPage from './AuthPage';
import PricingPage from './PricingPage';
import {DeviceProvider} from './DeviceControls';
import {AppErrorBoundary} from './AppStatus';
export default function App(){return <AppErrorBoundary full><DeviceProvider>{location.pathname.replace(/\/$/,'')==='/tarifs'?<PricingPage/>:<AuthPage/>}</DeviceProvider></AppErrorBoundary>;}
