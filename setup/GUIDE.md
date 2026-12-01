# Votre assistant pour vos biens : installation

Claude se souvient de vos immeubles, locataires, loyers et papiers, sans que vous ayez à tout réexpliquer.
Vos documents restent où ils sont : rien n'est modifié, déplacé ni supprimé.

Il vous faut : un ordinateur Windows 10 ou 11, un abonnement Claude payant (Pro), et environ 30 minutes.
La personne qui vous aide peut suivre au téléphone.

## 1. Installer (une seule ligne)

1. Appuyez sur la touche Windows, tapez **PowerShell**, ouvrez **Windows PowerShell** (pas « en tant qu'administrateur »).
2. Copiez cette ligne, collez-la dans la fenêtre bleue (clic droit), puis appuyez sur Entrée :

   ```
   irm https://raw.githubusercontent.com/ElayBarLev/landlord-assistant/main/setup/install.ps1 | iex
   ```

3. Suivez les questions. Quand une fenêtre s'ouvre, choisissez les dossiers où sont les papiers de vos biens.
   Seuls les noms des dossiers sont regardés ; vous choisirez ensuite avec Claude ce qui peut être lu.
4. Si Windows demande une autorisation, cliquez sur **Oui**.

## 2. Régler Claude (une fois)

Les noms des menus peuvent être un peu différents selon la version.

1. **Quittez Claude complètement** (icône près de l'horloge, clic droit, Quitter), puis rouvrez-le.
2. **Confidentialité :** Paramètres > Confidentialité, désactivez **« Aider à améliorer Claude »** (*Help improve Claude*).
   Vos locataires ne sont alors pas utilisés pour entraîner Claude.
3. **Plugin :** Personnaliser (*Customize*) > Plugins > Ajouter une marketplace > depuis GitHub :
   `ElayBarLev/landlord-assistant`. Installez **landlord** et activez **Synchroniser automatiquement** (*Sync automatically*).
4. **Projet :** Projets > Nouveau projet > **Utiliser un dossier** (*Use a folder*) > choisissez **My Properties**
   (dans votre dossier personnel). Ne connectez jamais un autre dossier, ni tout le disque.
5. **Instructions du projet :** collez ceci une fois :

   > Je suis propriétaire. Ma mémoire est le dossier My Properties. Au début de chaque tâche sur mes biens, utilise la compétence start du plugin landlord avant de répondre. Enregistre les faits durables dans le dossier avec la compétence remember. Prépare des brouillons de messages mais ne les envoie jamais. Ne supprime jamais mes fichiers. Réponds en français.

6. Choisissez le modèle **Sonnet**, et gardez le mode qui demande avant d'agir.
7. Facultatif : connectez **Gmail**, **Google Drive** ou **Dropbox** dans les connecteurs, si des papiers y sont.

## 3. Premier message

Dans le projet, collez ce texte (l'installation l'a déjà copié : Ctrl+V) :

> Bonjour Claude. Je suis propriétaire de plusieurs logements. Mon dossier My Properties est ma mémoire. Utilise le plugin landlord : commence par sa compétence start et configure-moi, une question à la fois. Ensuite lis library/MAP.md, explique-moi simplement comment mes papiers sont rangés sur mon ordinateur, et propose quels dossiers lire. Ne modifie, ne déplace et ne supprime jamais mes fichiers d'origine.

Quand vous dites oui à des dossiers, le programme les lit dans l'heure qui suit. Ensuite, par exemple :

- « Quand a-t-on refait la toiture rue Victor Hugo ? »
- « Qui n'a pas payé ce mois-ci ? »
- « Écris au locataire du 2A au sujet du bruit. »
- « J'ai mis un bail dans inbox. »
- « Décris les documents importants. »
- « Fais mon bilan du mois. »

## Au quotidien

- Travaillez dans le projet **My Properties**, avec l'application Claude ouverte.
- Un sujet = une tâche. Vous pouvez en commencer une nouvelle quand vous voulez : le dossier se souvient.
- Nouveau document à traiter : mettez-le dans `My Properties\inbox`.
- Une préférence (ton, langue, détails) : dites-la à Claude, il la garde.
- Vous voulez que l'assistant fonctionne autrement : dites-le à Claude, il prépare une demande à envoyer à la personne qui vous aide.

## Mises à jour

- Les instructions de Claude se mettent à jour seules. Si Claude dit qu'il est en retard : Personnaliser > Plugins > **Vérifier les mises à jour**.
- Le programme de bibliothèque : relancez la même ligne PowerShell quand la personne qui vous aide le demande. Vos choix sont gardés.
- Une sauvegarde de votre mémoire est faite chaque semaine dans le dossier choisi.

## Sécurité

- N'acceptez une connexion à distance que si **vous** avez appelé la personne qui vous aide. Personne d'autre.
- Ne donnez jamais vos mots de passe, codes de carte ou numéros de compte à Claude.
- Claude prépare les messages ; c'est vous qui les envoyez.
