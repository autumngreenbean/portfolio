/* What the music player plays.
     type: 'song'      source = filename of an mp3 in assets/music/
     type: 'playlist'  source = Spotify playlist link; then run  python3 assets/music/make-playlist.py
                       (downloads it with spotdl into assets/music/playlists/<id>/ and writes its playlist.json) */
const PLAYER = {
  // type: 'song',
  // source: 'Yahoo_オークション_-_SARUBON_さる坊_ヌイ_499_JPY_Out_of_stock.mp3',\

  type: 'playlist',
  source: 'https://open.spotify.com/playlist/0pCc6Y0exIkb05Drn8ybTD?si=b3113fa2bfab4275'
};

/* ------------------------------------------------------------
     After adding a title:

Run:  python3 scripts/make-screenshots.py   (re-run whenever screenshots are added/removed)
              python3 scripts/make-thumbs.py        (card thumbnail for the new entry)

FIELDS
     id          = identifier from the archive.org URL (archive.org/details/THIS_PART), or any unique name
     type        = "pdf" (local file, needs pdfUrl) | "html" (needs htmlPath) | omit for Internet Archive embed
     pdfUrl      = path to the local PDF, e.g. "pdfs/Some Game.pdf"
     console     = filter group and first bullet, e.g. "SNES" or "Media". Items without one only show under "All"
     tagline     = quiet line next to the title in the menu
     title       = the game / magazine name
     issue       = issue label / date shown under the card title
     genre, publisher, multiplayer (true/false) = extra card bullets; blank ones are hidden
     description = card blurb, and the text shown under the viewer
     note        = your webmaster's note (optional)
     analysisNote = file in notes/ shown instead of `note` (optional)
     screenshots = folder of screenshots, e.g. "assets/games/<gamename>", shown beside the description

   FORMATTING (works in description and note; anything else is shown literally):
     <br>                  line break
     <strong>..</strong>   bold
     <i>..</i>             italic
     <muted>..</muted>     lighter grey text
     <box>..</box>         bordered callout box (on the card blurb it shows as plain text)
     Tags can nest, e.g. <box><strong>Tip:</strong> press start</box>. Write "quotes" as \" inside a "..." string.

   TOP 10 (all optional, true to enable; they rank in list order):
     "currently-playing": true   ranks 1-5 (big cards)
     favorite: true              ranks 6-10 (compact rows)
     isNew: true                 "new" tag; also fills empty slots (see BACKFILL in index.html)
   ------------------------------------------------------------ */
const MAGAZINES = [
{
  id: "READMEOW",
  type: "html",
  htmlPath: "READMEOW.html",
  tagline: "READMEOW.md",
  title: "readmeow",
  hideNote: true
},

{
    id: "super-bomberman-3-sfc-hiresscans",
    screenshots: "assets/games/bomberman3",
    genre: "Action Puzzle",
    publisher: "Hudson Soft",
    multiplayer: true,
    type: "pdf",
    pdfUrl: "pdfs/Super Bomberman 3.pdf",
    console: "SNES",
    tagline: "Super Bomberman 3",
    title: "Super Bomberman 3",
    issue: "1995年10月",
    description: "<i>One night, the villain Bagular approaches a junkyard where the bodies of the Five Dastardly Bombers are. He pulls them into his UFO, sets them on tables and begins working on reviving them. Upon hearing this, White Bomber and Black Bomber set out to stop the group of enemies, and ultimately defeat Bagular himself.</i> <br> <br> Yes, I am playing this co-op and yes it is awesome. There are 5 themed worlds to play, and bosses that come after each one of them. The perma-upgrades make you feel powerful.",
    "currently-playing": true,
    featured: true,
    // isNew: true
  },

{
    id: "mother2sfchiresscans",
    screenshots: "assets/games/earthbound",
    genre: "RPG",
    publisher: "Nintendo",
    multiplayer: false,
    type: "pdf",
    pdfUrl: "pdfs/EarthBound_USA.pdf",
    console: "SNES",
    tagline: "Mother 2",
    title: "EarthBound",
    issue: "1994年8月",
    description: "",
    "currently-playing": true,
    featured: true,
    // isNew: true
  },

{
    id: "terranigma-eu",
    screenshots: "assets/games/terranigma",
    type: "pdf",
    pdfUrl: "pdfs/Terranigma.pdf",
    title: "Terranigma",
    tagline: "Dark & Light Gaia",
    console: "SNES",
    genre: "ACTION RPG",
    multiplayer: false,
    publisher: "JP Enix",
    favorite: true,
    "currently-playing": true,
    issue: "1995年10月20日",
    description: "\"<i>Dark Gaia tells Ark that all the people of Crysta including him are made of this substance which is floating in sky. Though what exactly is Crystal Blue? Is it a physical substance or something else?\"</i><br><br> <box>The game keeps a top-down perspective view of the world and utilizes an action-based real-time battle system that allows the player to perform different techniques depending on whether the protagonist is running, jumping, attacking, or using a combination of these three actions.</box><br>I just started this game on the SNES and will shield myself from putting screenshots here that I have not seen.<br><br> So far, the game is beautiful, immersive, and has a good OST.", 
  },

 {
    id: "Famitsu0555Aug061999",
    // screenshots: "assets/games/famitsu",
    type: "pdf",
    pdfUrl: "pdfs/Famitsu_0555_Aug_06_1999.pdf",
    console: "Media",
    favorite: true,
    tagline: "Layouts",
    title: "Famitsu",
    issue: "1999年8月6日",
    description: "Famitsu magazine issue from August 6, 1999.",
    note: "Kitten's note: Layouts to die for. p.107-121 . . . !!!   Best viewed in 2-page mode."
  },
    // https://archive.org/details/snes_EarthBound_USA
   {
    // https://archive.org/details/CastlevaniaLamentOfInnocenceManual/page/n7/mode/2up
    id: "Adventures_of_Cookie_and_Cream",
    screenshots: "assets/games/cookiecream",
    genre: "PUZZLE PLATFORMER",
    publisher: "FromSoftware",
    multiplayer: true,
    type: "pdf",
    pdfUrl: "pdfs/Adventures of Cookie & Cream, The (USA).pdf",
    tagline: "Cookie & Cream",
    "currently-playing": true,

    title: "Adventures of Cookie & Cream",
    console: "PS2",
    issue: "2001年4月",
    description: "Adorable co-op puzzle-platformer for the PS2 and Nintendo DS. FromSoftware once made cute games! We are almost done with this game :3 It's pretty challenging, has boss fights at the end of each themed world, and before each boss fight there are animated cutscenes that are insane 10/10",
    // analysisNote: "castlevania-lament-of-innocence-manual.html",
    favorite: true
  },
 {
    id: "super-puyo-puyo-2-sfc-hiresscan",
    screenshots: "assets/games/puyopuyo2",
    genre: "PUZZLE",
    publisher: "Compile",
    multiplayer: true,
    type: "pdf",
    pdfUrl: "pdfs/Super Puyo Puyo 2.pdf",
    console: "SNES",
    tagline: "Jelly",
    title: "Super Puyo Puyo 2",
    issue: "1995年12月",
    description: "Match-4 slimey Puyos against a strange rival. I've been addicted to this game. The way the jellies combine is heavenly but the CPU AI is scary. Once I figure out this tech I will be a new evolved entity. I'm playing this on an SNES emulator you can download from the App Store.",
    // analysisNote: "pc-page-guru-1994-04.html",
    featured: true,
    "currently-playing": true,
    // isNew: true
  },

{
    // https://archive.org/details/baroquemanualscanjpsegasaturn/mode/2up
    id: "baroquemanualscanjpsegasaturn",
    pdfUrl: "pdfs/Baroque.pdf",
    type: "pdf",
    genre: "ROGUELIKE RPG",
    publisher: "Entertainment Software Publishing",
    multiplayer: false,
    console: "Saturn",
    tagline: "Roguelite Dungeon Crawler",
    title: "Baroque",
    issue: "1998年5月",
    description: "This variation of Baroque on the Sega Saturn is esteemed as the 'best' variation of all the console editions.",
    analysisNote: "baroque.html",
    "currently-playing": true,
    featured: true,
    // isNew: true
  },
{
    // https://archive.org/details/kuru-kuru-kururin-complete-manual-guide-book/
    id: "kuru-kuru-kururin-complete-manual-guide-book",
    screenshots: "assets/games/kururin",
    type: "pdf",
    pdfUrl: "pdfs/Kuru Kuru Kururin.pdf",
    genre: "PUZZLE",
    publisher: "Nintendo",
    multiplayer: true,
    console: "GBA",
    tagline: "Rotating stick game",
    title: "Kuru Kuru Kururin",
    issue: "2001年3月",
    description: "this rotating stick game is addicting and perfect",
    // "currently-playing": true,
    featured: true,
    rating: "5/5",
    // isNew: true
  },
  // {
  //   // https://archive.org/details/CastlevaniaLamentOfInnocenceManual/page/n7/mode/2up
  //   id: "CastlevaniaLamentOfInnocenceManual",
  //   // type: "pdf",
  //   category: "Video Games",
  //   tagline: "vampires ooo scary!!",
  //   title: "Castlevania: Lament of Innocence",
  //   issue: "2003",
  //   description: "",
  //   analysisNote: "castlevania-lament-of-innocence-manual.html",
  //   featured: true,
  //   isNew: true
  // },


  {
    id: "PC-Page-Guru-1994-04",
    type: "pdf",
    pdfUrl: "pdfs/PC_Page_Guru_1994_04_300DPI_Adobe_Acrobat_OCR.pdf",
    console: "Media",
    tagline: "",
    title: "PC-Page Guru",
    issue: "1994年4月",
    description: "snippets of 90s Japanese underground internet media",
    analysisNote: "pc-page-guru-1994-04.html",
    featured: true,
    isNew: true,
  },
  {
    id: "Saru-Getchu-Perfect-Guide-Book",
    screenshots: "assets/games/apeescape",
    // type: "pdf",
    // pdfUrl: "https://archive.org/details/Saru-Getchu-Perfect-Guide-Book/Saru%20Getchu%20Perfect%20Guide%20Book/page/n7/mode/2up",
    console: "PS1",
    tagline: "",
    title: "Ape Escape",
    issue: "1999年5月",
    description: "The truly perfect guide book.",
    note: "Kitten's note: What more could you possibly want from a strategy guide?"
  },

  {
    id: "manimani_booklet",
    screenshots: "assets/games/katamari",
    // pdfUrl: "https://archive.org/details/manimani_booklet/page/n3/mode/2up",
    console: "Switch 2",
    tagline: "OST Booklet",
    title: "Once Upon a Katamari",
    issue: "",
    description: "Once Upon A Katamari Original Soundtrack's digital booklet.",
    note: "Kitten's note: We are moved to tears by the size of this thing."
  },

  // {
  //   id: "space-channel-5-gyun-gyun-book",
  //   // type: "pdf",
  //   // pdfUrl: "https://archive.org/details/space-channel-5-gyun-gyun-book/Space%20Channel%205%20Gyun%20Gyun%20Book/page/n31/mode/2up",
  //   category: "Video Games",
  //   tagline: "SPACE CHANNEL 5 Guide",
  //   title: "Space Channel 5 - Gyun Gyun Book",
  //   issue: "",
  //   description: "Space Channel 5",
  //   note: "Kitten's note: What is Gyun Gyun? I have no idea. A fabulously stimulating booklet."
  // },
{
  id: "Mario_Paint_Japan_USA",
  screenshots: "assets/games/mariopaint",
  type: "pdf",
  pdfUrl: "pdfs/Mario%20Paint%20-%20Player's%20Guide%20(1993).pdf",
  console: "SNES",
  tagline: "",
  title: "Mario Paint",
  issue: "1992年6月",
  description: "Mario Paint on the Super Nintendo Entertainment System.",
  note: "Kitten's note: Meow. The perfect game for painting.",
  favorite: true
},

{
  id: "super-monkey-ball-2-prima-strategy-guide",
  screenshots: "assets/games/monkeyball2",
  type: "pdf",
  pdfUrl: "pdfs/SuperMonkeyBall2primasOfficialStrategyGuide-2002.pdf",
  console: "Gamecube",
  tagline: "",
  title: "Super Monkey Ball 2",
  issue: "2002年8月",
  description: "Complete guide and strategies for Super Monkey Ball 2.",
  note: "Kitten's note: I like being a monkey in a ball.",
  favorite: true
},
  // {
  //   id: "james-p-carse-finite-and-infinite-games",
  //   // type: "pdf",
  //   // pdfUrl: "https://archive.org/details/james-p-carse-finite-and-infinite-games/page/11/mode/2up",
  //   category: "Analysis",
  //   tagline: "Finite and Infinite Games",
  //   title: "James P. Carse",
  //   issue: "1986",
  //   description: "Finite and Infinite Games by James P. Carse.",
  //   note: "Kitten's note: The nature of games. A bit silly, but someone had to write about it. The semantics/language is broad enough to make you think about things other than games too, which is nice."
  // },
  //   {
  //     id: "TokyoPop01AugSep1999",
  //     category: "Anime",
  //     tagline: "Exclusive Manga",
  //     title: "TOKYOPOP",
  //     issue: "Aug/Sep 1999",
  //     description: "GUNDAM, Knight Rayearth, Parasyte",
  //     note: "Kitten's note: I haven't read this yet. I'll put notes here later."
  //   },
  //   {
  //     id: "TheNet01Jun1995",
  //     category: "Computing",
  //     tagline: "Your CyberSpace Companion",
  //     title: "The Net",
  //     issue: "June 1995",
  //     description: "All about interacting with the Internet.",
  //     note: "Kitten's note: I haven't read this yet. I'll put notes here later."
  //   },
  //   {
  //     id: "TODAYV02N06",
  //     category: "Computing",
  //     tagline: "The Videotex/Computer Magazine",
  //     title: "Today",
  //     issue: "Vol. 2, No. 6",
  //     description: "An exploration in modern computing devices to optimize your everyday life. Computers, devices, software, and games.",
  //     note: "Kitten's note: I haven't read this yet. I'll put notes here later."
  //   },
];

/* Stamps along the bottom of the page: drop an image in assets/stamps/ and add its filename here. */
const STAMPS = ['1.jpg', '2.jpeg', '3.jpeg', '4.jpg'];
