import {ArrowRight, Building2, House, Wallet, FileText, MapPin, ShieldCheck, Users, ChartNoAxesCombined, Smartphone, Check, Globe} from 'lucide-react';
import {DeviceControls} from './DeviceControls';
import './landing.css';

const features=[
 {icon:Building2,title:'Patrimoine immobilier',description:'Centralisez vos maisons, appartements, boutiques, immeubles et unités.'},
 {icon:Users,title:'Clients, baux et loyers',description:'Suivez les échéances, les versements et les reçus depuis un seul espace.'},
 {icon:Wallet,title:'Caisse et finances',description:'Enregistrez vos recettes, dépenses et reversements aux propriétaires.'},
 {icon:MapPin,title:'Foncier et ventes',description:'Organisez vos terrains, réservations, ventes et paiements échelonnés.'},
 {icon:FileText,title:'Documents et rapports',description:'Retrouvez vos dossiers, contrats et états financiers imprimables.'},
 {icon:Globe,title:'Annonces immobilières',description:'Présentez vos biens disponibles sur la marketplace après validation.'},
];
export default function LandingPage(){
 return <div className="commercial-page">
  <a className="commercial-skip" href="#commercial-main">Aller au contenu</a>
  <header className="commercial-header"><div className="commercial-header-inner">
   <a href="/accueil" className="commercial-brand"><img src="/logo.svg" width="44" height="44" alt=""/><span><strong>IMMO MALI PRO</strong><small>Une solution BTDIGIT</small></span></a>
   <nav aria-label="Navigation commerciale"><a href="#fonctionnalites">Fonctionnalités</a><a href="/tarifs">Tarifs</a><a href="/annonces">Annonces</a></nav>
   <div className="commercial-header-actions"><DeviceControls compact/><a className="commercial-button commercial-button-outline" href="/">Mon espace</a></div>
  </div></header>
  <main id="commercial-main" className="commercial-main">
   <section className="commercial-hero">
    <div className="commercial-intro"><span className="commercial-eyebrow"><MapPin size={15}/> L'immobilier au Mali</span>
     <h1>Votre immobilier.<br/><em>Votre sérénité.</em></h1>
     <p>Gérez votre patrimoine, vos locataires et vos finances dans un espace professionnel, simple et conçu pour votre activité au Mali.</p>
     <div className="commercial-actions"><a className="commercial-button commercial-button-primary" href="/?inscription=agency">Créer un compte <ArrowRight size={18}/></a><a className="commercial-button commercial-button-outline" href="/tarifs">Découvrir les tarifs</a></div>
     <div className="commercial-promises"><span><Check size={16}/> Montants en FCFA</span><span><Check size={16}/> PC, tablette et mobile</span><span><Check size={16}/> Accès par rôle</span></div>
    </div>
    <div className="commercial-visual" aria-label="Aperçu illustratif des fonctionnalités">
     <div className="commercial-visual-top"><span className="commercial-preview-brand"><img src="/logo.svg" alt="" width="34" height="34"/> Espace immobilier</span><span className="commercial-preview-label">Aperçu illustratif</span></div>
     <div className="commercial-visual-title"><div><small>VOTRE ACTIVITÉ</small><h2>Tout sous contrôle.</h2></div><ChartNoAxesCombined size={30}/></div>
     <div className="commercial-preview-grid">{[{icon:House,label:'Biens',sub:'Patrimoine'},{icon:Users,label:'Locataires',sub:'Baux & échéances'},{icon:Wallet,label:'Loyers',sub:'Encaissements'},{icon:FileText,label:'Rapports',sub:'Suivi financier'}].map(({icon:Icon,label,sub})=><div key={label}><Icon size={23}/><strong>{label}</strong><small>{sub}</small></div>)}</div>
     <div className="commercial-preview-bottom"><ShieldCheck size={22}/><span><strong>Un espace sécurisé</strong><small>Vos accès et vos données restent séparés.</small></span></div>
    </div>
   </section>
   <section id="fonctionnalites" className="commercial-section"><span className="commercial-eyebrow">VOTRE QUOTIDIEN, SIMPLIFIÉ</span><h2>Tout ce dont vous avez besoin.</h2><p>Des outils organisés autour de votre métier, sans multiplier les logiciels.</p>
    <div className="commercial-features">{features.map(({icon:Icon,title,description})=><article key={title}><span className="commercial-feature-icon"><Icon size={24}/></span><h3>{title}</h3><p>{description}</p></article>)}</div>
   </section>
   <section className="commercial-section"><span className="commercial-eyebrow">UN ESPACE POUR CHACUN</span><h2>Choisissez votre profil.</h2><div className="commercial-profiles">
    <article><Building2 size={29}/><h3>Agence immobilière</h3><p>Organisez votre équipe, vos biens et votre activité avec des permissions adaptées.</p><a href="/?inscription=agency">Créer un compte agence <ArrowRight size={16}/></a></article>
    <article><House size={29}/><h3>Propriétaire indépendant</h3><p>Suivez votre patrimoine et vos revenus sans structure complexe.</p><a href="/?inscription=owner">Créer un compte propriétaire <ArrowRight size={16}/></a></article>
    <article><Users size={29}/><h3>Client</h3><p>Accédez aux informations que votre professionnel partage avec vous.</p><a href="/?inscription=client">Créer un compte client <ArrowRight size={16}/></a></article>
   </div></section>
   <section className="commercial-band"><div><Smartphone size={30}/><h2>Votre bureau vous accompagne.</h2><p>Installez l’application sur un appareil compatible et retrouvez votre espace en ligne. Les opérations métier nécessitent une connexion au serveur.</p></div><div><ShieldCheck size={30}/><h2>Des accès maîtrisés.</h2><p>Double authentification pour les comptes professionnels, droits par rôle et séparation des organisations.</p></div></section>
   <section className="commercial-cta"><div><h2>Prêt à organiser votre activité ?</h2><p>Consultez les formules publiées et choisissez celle qui correspond à vos besoins.</p></div><a className="commercial-button commercial-button-primary" href="/tarifs">Voir les offres <ArrowRight size={18}/></a></section>
  </main>
  <footer className="commercial-footer"><a className="commercial-brand" href="/accueil"><img src="/logo.svg" alt="" width="36" height="36"/><span><strong>IMMO MALI PRO</strong><small>Une solution BTDIGIT</small></span></a><nav aria-label="Liens de pied de page"><a href="/tarifs">Tarifs</a><a href="/annonces">Annonces</a><a href="/">Connexion</a></nav></footer>
 </div>;
}
