import {ArrowRight, Building2, CheckCircle2, ChevronDown, House, KeyRound, ShieldCheck, Smartphone, UserRound, Users} from 'lucide-react';
import './landing-extras.css';

const inspirations=[
 {title:'Villa contemporaine',kind:'Architecture moderne',description:'De belles photos, des volumes lisibles et une présentation qui donne envie de découvrir le bien.',src:'https://images.unsplash.com/photo-1766603636483-84b2a2b8ee89?auto=format&fit=crop&w=1200&q=82',alt:'Maison contemporaine à la façade en bois avec jardin',credit:'Alef Morais',creditUrl:'https://unsplash.com/photos/modern-house-with-wooden-facade-and-green-lawn-p9jDz1AbLig'},
 {title:'Maison familiale',kind:'Cadre de vie',description:'Une galerie lumineuse pour aider les visiteurs à imaginer leur futur logement.',src:'https://images.unsplash.com/photo-1778166166309-d61053ea331c?auto=format&fit=crop&w=1200&q=82',alt:'Maison blanche moderne avec arbres et clôture',credit:'Valentin Lacoste',creditUrl:'https://unsplash.com/photos/modern-white-house-with-dark-fence-and-trees-wPC6PljvCt4'},
 {title:'Résidence de caractère',kind:'Détails soignés',description:'Des visuels de qualité qui mettent en valeur l’architecture et les espaces.',src:'https://images.unsplash.com/photo-1769016760743-eb89fdfdd32e?auto=format&fit=crop&w=1200&q=82',alt:'Maison élégante blanche aux revêtements sombres',credit:'Maximilian Bungart',creditUrl:'https://unsplash.com/photos/modern-white-house-with-dark-vertical-siding-Vaf7VbqqxB0'},
];

const questions=[
 {question:'Comment un locataire accède-t-il à son espace ?',answer:'Il crée un compte Client et se connecte. Son agence lui communique son code permanent : il peut alors envoyer une demande d’accès depuis son espace. Le directeur vérifie son identité, choisit sa fiche locataire et autorise l’accès. L’agence peut aussi lui remettre un code privé à usage unique pour relier son dossier.'},
 {question:'Je suis bailleur et mon bien est géré par une agence. Quel compte choisir ?',answer:'Choisissez Client. Demandez à votre agence un code privé pour votre fiche de bailleur, puis envoyez la demande de liaison depuis votre espace client. Après vérification et autorisation par l’agence, vous retrouverez les informations et documents que votre relation permet de consulter.'},
 {question:'Je loue mes propres maisons sans agence. Comment accéder à la gestion ?',answer:'Choisissez Propriétaire indépendant lors de l’inscription. Après connexion et mise en place de la sécurité du compte, vous accéderez à votre espace professionnel pour gérer votre patrimoine selon votre formule et vos droits.'},
 {question:'L’inscription donne-t-elle immédiatement accès aux dossiers d’une agence ?',answer:'Non. Un compte Client peut se connecter, mais les dossiers restent protégés jusqu’à la vérification et l’autorisation de l’agence. Un code seul ne donne jamais directement accès aux documents.'},
 {question:'Comment créer mon compte IMMO MALI ?',answer:'Choisissez Agence immobilière, Propriétaire indépendant ou Client, renseignez vos informations, créez un mot de passe d’au moins 12 caractères, puis connectez-vous. Les comptes professionnels activent également la double authentification.'},
 {question:'Puis-je consulter mon espace depuis un téléphone ?',answer:'Oui. L’interface est adaptée au téléphone, à la tablette et à l’ordinateur. L’application peut être installée sur un appareil compatible ; une connexion au serveur reste nécessaire pour les opérations métier.'},
 {question:'Ces photographies montrent-elles des maisons disponibles au Mali ?',answer:'Non. Ce sont des photographies d’illustration pour montrer la qualité de présentation possible. Pour consulter les offres réelles publiées et validées, ouvrez la rubrique Annonces.'},
];

export function HouseGallery(){
 return <section id="exemples" className="commercial-section inspiration-section" aria-labelledby="inspiration-heading">
  <div className="inspiration-heading">
   <div><span className="commercial-eyebrow">DES BIENS MIS EN VALEUR</span><h2 id="inspiration-heading">L’immobilier mérite une belle vitrine.</h2><p>Maisons, villas et résidences : présentez chaque bien avec des images élégantes et des informations faciles à parcourir.</p></div>
   <a className="inspiration-explore" href="/annonces">Voir les annonces publiées <ArrowRight size={18}/></a>
  </div>
  <div className="inspiration-grid">
   {inspirations.map((item,index)=><article className="inspiration-card" key={item.title}>
    <div className="inspiration-photo"><img src={item.src} alt={item.alt} loading="lazy" decoding="async" sizes="(max-width: 700px) 100vw, (max-width: 1050px) 50vw, 33vw"/><span className="inspiration-index">0{index+1} / 03</span></div>
    <div className="inspiration-card-body"><span className="inspiration-kind">{item.kind}</span><h3>{item.title}</h3><p>{item.description}</p><small>Photo : <a href={item.creditUrl} target="_blank" rel="noopener noreferrer">{item.credit}</a> · Unsplash</small></div>
   </article>)}
  </div>
  <p className="inspiration-disclaimer">Photographies d’inspiration uniquement : ces maisons ne sont pas des annonces à louer ou à vendre sur IMMO MALI.</p>
 </section>;
}

export function RegistrationGuide(){
 const steps=[
  {icon:UserRound,title:'Choisissez votre profil',description:'Agence, propriétaire indépendant ou client : sélectionnez l’espace qui correspond à votre situation.'},
  {icon:ShieldCheck,title:'Créez votre compte',description:'Renseignez vos coordonnées et votre mot de passe. Les comptes professionnels activent la double authentification.'},
  {icon:CheckCircle2,title:'Accédez à vos services',description:'Connectez-vous. Les clients reliés à une agence accèdent à leurs dossiers après validation de leur demande.'},
 ];
 return <section id="inscription" className="commercial-section onboarding-section" aria-labelledby="onboarding-heading">
  <span className="commercial-eyebrow">COMMENT COMMENCER ?</span><h2 id="onboarding-heading">Votre inscription en 3 étapes.</h2><p>Un parcours simple, que vous gériez des biens ou souhaitiez consulter votre dossier.</p>
  <div className="onboarding-grid">{steps.map(({icon:Icon,title,description},index)=><article className="onboarding-step" key={title}><div className="onboarding-step-top"><span className="onboarding-number">0{index+1}</span><Icon size={24} aria-hidden="true"/></div><h3>{title}</h3><p>{description}</p></article>)}</div>
  <div className="onboarding-actions"><a className="commercial-button commercial-button-primary" href="/?inscription=agency">Inscrire mon agence <ArrowRight size={17}/></a><a className="commercial-button commercial-button-outline" href="/?inscription=owner">Je suis propriétaire</a><a className="commercial-button commercial-button-outline" href="/?inscription=client">Je suis client</a></div>
 </section>;
}

export function AccessGuide(){
 return <>
  <section id="acces-client" className="commercial-section access-section" aria-labelledby="access-heading">
   <span className="commercial-eyebrow">UN ACCÈS À CHAQUE MÉTIER</span><h2 id="access-heading">Locataire, bailleur ou propriétaire : comment accéder à votre espace ?</h2>
   <div className="access-grid">
    <article className="access-card"><span className="access-icon"><Users size={24}/></span><h3>Je suis locataire</h3><ol><li>Je crée un compte <strong>Client</strong>.</li><li>Je demande le code permanent de mon agence et j’envoie ma demande d’accès.</li><li>Le directeur vérifie mon identité et m’autorise à consulter mon dossier.</li></ol><a href="/?inscription=client">Créer mon compte client <ArrowRight size={17}/></a></article>
    <article className="access-card"><span className="access-icon"><KeyRound size={24}/></span><h3>Je suis bailleur suivi par une agence</h3><ol><li>Je crée un compte <strong>Client</strong>.</li><li>Mon agence me remet un code privé de liaison.</li><li>Je soumets ce code ; après validation, je consulte mes biens et les documents autorisés.</li></ol><a href="/?inscription=client">Accéder à mon espace bailleur <ArrowRight size={17}/></a></article>
    <article className="access-card"><span className="access-icon"><House size={24}/></span><h3>Je gère mes biens moi-même</h3><ol><li>Je choisis <strong>Propriétaire indépendant</strong>.</li><li>Je crée mon compte professionnel et sécurise ma connexion.</li><li>J’accède aux outils de gestion disponibles selon mes droits.</li></ol><a href="/?inscription=owner">Créer mon espace propriétaire <ArrowRight size={17}/></a></article>
   </div>
   <div className="access-note"><ShieldCheck size={20}/><p>Protection des dossiers : aucun compte client n’obtient accès aux données d’une agence sans vérification et autorisation.</p></div>
  </section>
  <section id="faq" className="commercial-section commercial-faq" aria-labelledby="faq-heading">
   <div className="faq-heading"><div><span className="commercial-eyebrow">QUESTIONS FRÉQUENTES</span><h2 id="faq-heading">Tout comprendre, simplement.</h2><p>Les réponses essentielles avant de créer un compte ou de rejoindre votre agence.</p></div><a className="inspiration-explore" href="/?inscription=client">Ouvrir mon espace <ArrowRight size={18}/></a></div>
   <div className="faq-list">{questions.map(({question,answer})=><details key={question} className="faq-item"><summary><span>{question}</span><ChevronDown size={21} aria-hidden="true"/></summary><p>{answer}</p></details>)}</div>
   <div className="faq-bottom"><div><Building2 size={22}/><span>Vous recherchez plutôt un logement ?</span></div><a href="/annonces">Explorer les annonces <ArrowRight size={17}/></a><div><Smartphone size={20}/><span>Compatible mobile et ordinateur</span></div></div>
  </section>
 </>;
}
