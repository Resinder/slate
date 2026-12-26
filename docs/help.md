# Help

One text for the guides on the pages and for “Ask Slate”; `backend/help.py` reads it. A heading starts a part, and the comment under it
holds its id and address; the one after it has words people use for this part that are not in its text, also in Turkish, so that a question finds it.
Each part holds at most 3000 characters: the writer gets only the parts that fit the question. A numbered line is a step of the guide on that page; the comment at its end says which element it points at.

## Home
<!-- home #/ -->
<!-- words: start begin first anasayfa ana sayfa başla nereden arama bul -->
The first page. Every kind of thing Slate Studio makes has a room of its own, and this page leads to all of them.

1. **Choose what to make.** Each door opens a room: a film, an ad, your own clips on a timeline, a video, a picture, a logo, a poster, a 3D model, music, a voice, a video in another language, or what your own ComfyUI workflow makes. <!-- #doors -->
2. **Or begin with a file.** Pick a picture, a video or a sound, and Slate Studio offers what can be made of it. You can also drop the file on this page. <!-- [data-act=start] -->
3. **Go on where you stopped.** Your latest work appears here. Everything else is under Your work. <!-- #latest -->

**Search** in the menu, or Ctrl+K on any page, finds your work, projects, the library, brands, presets, workflows, pages, settings and help. In an open film it also finds scenes. You can type a question too.

## Film
<!-- film #/make/film -->
<!-- words: movie story idea create hikaye senaryo öykü film yap fikir sahne sayısı yatay dikey -->
An idea becomes a storyboard: scenes with pictures, words and sounds that you can change. Nothing is rendered until you press the render button.

1. **Say what it is about.** A few sentences are enough, in any language. The writer turns them into scenes. <!-- #synopsis -->
2. **Choose look and shape.** A look gives all scenes the same style. The shape decides where the film fits: 9:16 for phones, others under “More”. <!-- .setup -->
3. **Set scenes and language.** Say how many scenes there are, which language is spoken, and whether the people in the film talk. <!-- .bar -->
4. **Begin with what you have.** “From your files”: up to 8 pictures or videos, and every file becomes one scene. “From your library”: people, places and things that the film is about. “Finished script”: paste it, or open a PDF, Word, Final Draft or text file. Every word stays as you wrote it, you see at once which scenes it makes, and a long one becomes more films. A preset brings the settings of an earlier film. <!-- .kind -->
5. **Write the storyboard.** The writer loads first, so this can take a minute. “Start blank” gives you an empty storyboard without the writer. <!-- .go .primary -->

## Ad
<!-- ad #/make/ad -->
<!-- words: advert commercial promo spot product customer reklam tanıtım ürün satış müşteri -->
A short spot for a product. It works like a film, with a call to action and an end card.

1. **Describe the product.** What it is, who it is for, and the feeling it should leave. <!-- #synopsis -->
2. **Say what people should do.** The call to action, for example “Order yours today”. <!-- [data-d=cta] -->
3. **Show the product.** Choose it from your library, or give the address of its web page: Slate Studio takes its name, description and picture. With several products you can have one ad for each, all in the same style. With your own files, every file becomes one scene. If the client has already approved the text, choose “Finished script”: not a word is changed. <!-- .kind -->
4. **Write the storyboard.** You can change every scene before anything is rendered. Your logo and the end card are among the settings of the film, under Text. <!-- .go .primary -->

Some models may not be used for ads or other paid work, or only below a yearly revenue. The Models page says which.

## Edit
<!-- edit #/make/edit -->
<!-- words: cut montage join kurgu montaj birleştir kes klip kendi videolarım -->
Your own videos, photos and music on a timeline. No model is needed.

1. **Drop your files here.** Videos, photos and music. They come in order on a timeline, which opens. <!-- [data-act=startedit] -->
2. **Or start empty.** You can add files later, and things you made in the other rooms too. <!-- [data-act=blank] -->

## The open film
<!-- storyboard #/make/film -->
<!-- words: undo redo scene take character cast consistent same geri al sahne çekim karakter oyuncu kadro aynı görün tutarlı açılış yeniden çiz kendiliğinden kaydet -->
The storyboard and the timeline of a film or an ad. Changes are saved by themselves; Ctrl+Z takes them back.

1. **Storyboard or timeline.** The storyboard shows every scene as a card, the timeline shows the film. What you chose stays chosen when you switch. <!-- #vtabs -->
2. **Choose a scene.** Click its card, or its clip on the timeline. Drag it to move it; on the timeline, pull its edges to trim it. On a phone it opens in a sheet, with the rest under More. <!-- .board,#strip -->
3. **Change it.** With a scene chosen, its picture, movement, sound and text are here. Without one, these are the settings of the whole film: look, cast, voice, music, text, finish and story. <!-- #side -->
4. **Look first, then render.** “Preview pictures” draws only the first picture of every scene, which is quick. “Render film” makes the whole film. When it is finished, “Export” is here. <!-- #acts -->

A changed scene is marked “Edited”, and “Update film” renders only what changed. You can stop at any time: what is finished is kept, and “Continue” goes on from there.

When a scene goes on from the one before without a cut, you can still make either of them again alone: the new take starts where the scene before ends, and ends where the scene after starts. Scenes in which lips move or that follow your video cannot do this; then “Redo the shot from here” makes the scenes after it again too.

Every render of a scene is kept as a take, and you choose which one is in the film. The writer can change one scene, add a scene, or go through the whole script: say what should be different, for example “make it night”.

Under Voice, “Use my voice” sounds most natural. Or say how the film is told, and Slate Studio makes a narrator for it. “Who tells the film” gives the narration to somebody of the cast, in the voice of their own lines. How a character sounds, for example “male, elderly, deep and hoarse”, stands under Cast: change the words, and their lines get another voice.

“Try other openings”, under Story, suggests three other first scenes. Each one you choose becomes a film of its own beside this one, and only its first scene is made new. Show them to different people, and keep the one they stay for.

The cast holds people, places and things that come back. Slate Studio draws each one once and builds the scenes from that picture, so they stay the same. This needs the model FLUX.2 klein.

“Do they look the same?”, under Cast, shows every person, thing and place that is seen in several scenes, side by side, and says where one looks different: another coat, another colour, a boy instead of a girl. Slate Studio checks this after each render. “Make scene 4 match” puts the right look into the cast and marks the scene; update the film to make it again. What comes from the library has “match the library” there: its picture counts. If the difference is meant, open the scene and press “It is fine like this”.

## The storyboard of a film
<!-- cards #/make/film -->
<!-- words: storyboard card move order reorder several select print pdf kart taşı sırala sıra seç yazdır storyboard'u -->
The storyboard shows every scene as a card. Click a card and the scene opens in the panel beside it; the board stays where it is.

Name somebody or something from the cast in a scene’s words, also with a Turkish ending (Kaya’nın), and it is in the scene a moment later. Whoever you take off a scene stays off. Words under Sound that begin with a name, like “Kaya: Come on!”, offer “Kaya says this”.

A card says who is in the scene and where it is, how the camera moves, how long it lasts, whether it is rendered, and how many notes and pictures it has. “Pictures” shows only the pictures, so that more fit on the screen.

To move a scene, drag its card; on a phone, hold it first. With the keyboard, Alt and an arrow moves it, and the arrows alone go from card to card. “Move to…”, beside the scene's name, puts it at a place far away. Ctrl or Shift and a click chooses several, which move together. A picture or video dropped on a card is for that scene; beside the cards it becomes a new one.

“Print or PDF”, over the cards, puts the storyboard on paper: every scene with its picture, its words and its length, the cast, and a line to sign. In the print window, choose “Save as PDF” to send it to somebody who has to approve it.

## An open edit
<!-- timeline #/make/edit -->
<!-- words: split trim freeze speed clip photo zaman çizelge böl kırp dondur hızlandır yavaşlat klip kısalt noise hum echo loud dark shaky better gürültü uğultu yankı karanlık titrek iyileştir -->
The timeline of the Edit room.

1. **Arrange your clips.** Drag to move, pull the edges to trim. Slide a clip a little over the one beside it, and the two blend. <!-- #time -->
2. **Cut at the play head.** Split, freeze the picture, duplicate, delete, put words on a clip. “?” lists the keys. On a phone, the rest is under Tools. <!-- #tools -->
3. **Set each clip.** With a clip chosen: speed, loudness, text, and how it fits the frame. Without one: format, music, voice, captions and title. <!-- #side -->
4. **Finish the film.** This makes one video file. After that you can export it. <!-- #acts -->

“Take out breaths and pauses”, on a clip with speech, listens and shows what it found: breaths, long pauses, filler words, words said twice. Listen to each, choose, and cut them all at once. A long pause gets as short as the speaker’s usual one. Filler words and repeats need the model Dubbing. “Closer” sets how near a clip is seen.

“Improve sound and picture” measures a clip of yours: background noise, hum, echo, a voice too quiet or uneven, too dark, pale, a wrong colour, a shaky camera, grain. It ticks what is worth mending; you choose what and how much. Your own file never changes, and “Take back” returns to it. New details for a small picture take long and need SeedVR2; they are never ticked for you.

“Captions”, on a clip in which somebody speaks, writes down what is said, in any of the 12 languages; for all your clips at once it is under Text, when no clip is chosen. “Correct the captions” shows the lines, to listen to and to correct by hand: the times stay with the words. It needs the model Dubbing.

The + adds a scene from one sentence, a file, a title or a black moment.

Pull the end of a sound to make it longer than its file: music goes on in time, wind without a gap, and a voice speaks slower. Its line sets how loud it is, its two dots fade it; so do its settings. Sounds move with their clips, unless you turn that off beside “T” or under Tools.

A right click on a clip or a sound opens its menu. Drop files on the timeline at any time. A photo stands still, or the camera glides over it. The model Bernini-R can change a finished clip.

## Video
<!-- video #/make/video -->
<!-- words: clip animate camera canlandır hareketlendir kamera video yap fotoğrafı -->
One clip from words, from a picture that starts to move, or from a video of your own.

1. **Say what you want to see.** Who does what, and where. <!-- [name=topic] -->
2. **Direct the camera.** Shot, angle, lens, light and movement, each chosen from an example. You can leave all of them open. <!-- .choices4 -->
3. **Start from your own file.** A picture is brought to life. A video stays as it is and gets a voice, music or effects. <!-- .dropzone -->
4. **Make it.** You can order several versions at once. The result appears on this page. <!-- .send -->

“Change my video” keeps the movement and the camera and changes the look, the light or who is in it (model Bernini-R). A person's lips follow the words when you start from a picture with a clear face and write what is said (model LTX-2).

## Picture
<!-- picture #/make/picture -->
<!-- words: image photo background transparent brush paint over remove object repair hand retouch inpaint boya fırça sil kaldır düzelt el draw resim görsel fotoğraf arka plan şeffaf saydam çiz -->
Draw a picture, or change one you have.

1. **Say what you want to see.** Or say what should be different when you bring a picture of your own. <!-- [name=topic] -->
2. **Add your pictures.** Up to 4. Name them in your words: “the woman from image 1 holds the bottle from image 2”. <!-- .dropzone -->
3. **Make it.** Order up to 4 versions and keep the best one. <!-- .send -->

For a picture without a background, switch on the transparent background. With a picture of your own and no words, only its background is taken away. The result is a PNG.

“Paint over a part” changes only what you paint over: repair a hand, take something out, or add something. Paint a little over its edge, then say what should be there and choose “Draw it”, or choose “Take it out”. You see the result first, and can have another version; “Use it” makes a new picture of it here, and the one before stays. Everything you did not paint over stays exactly as it is. The same button is at the picture of a scene, of somebody in the cast, of a poster and of an entry in the library. This needs the model FLUX.2 klein. A picture without a background cannot be painted over: do that first, then take the background away.

## Logo
<!-- logo #/make/logo -->
<!-- words: icon mark symbol svg logo amblem simge işaret -->
A mark and a name that stay sharp at any size.

1. **Write the name.** A second line is possible. <!-- [name=name] -->
2. **Describe the mark.** Say what it should show, or leave it empty for a logo of letters only. You can also bring a sketch. <!-- [name=topic] -->
3. **Make it, then change it.** Words, lettering, layout and colours change at once, without waiting. <!-- .send -->

The download is a zip with SVG and PNG, in colour, white and black. A film can take the logo. Slate Studio does not check trademarks: look for similar logos before you use one.

## Poster
<!-- poster #/make/poster -->
<!-- words: flyer social post carousel print afiş poster broşür gönderi kaydırmalı sosyal medya instagram -->
Posters and pictures for social media: words, picture and layout as one design in six sizes.

1. **Say what it is for.** The writer finds the words and the picture. Or write the words yourself. <!-- [name=topic] -->
2. **One picture or several.** A post to swipe through has up to ten: a cover, and one thought on each picture after it. <!-- [name=pages] -->
3. **Make it.** The same design comes in all six sizes, from a square post to A4. <!-- .send -->
4. **Change what you like.** Words, colours, lettering, layout and the place of the picture: you see every size at once. <!-- #edit -->

Under the open poster, “Add a picture to swipe to” makes a post of any poster. Each picture has its own words, layout and, if you like, its own photo or drawing; colours, lettering and logo are shared. Earlier and Later change the order.

Downloads are a PNG for each size, a PDF for printing, or everything as a zip. In the zip of a post to swipe through, the square, portrait and story sizes are folders with the pictures in their order. LinkedIn takes such a post as one PDF: “PDF for LinkedIn”.

## 3D
<!-- object #/make/object -->
<!-- words: 3d model glb blender turntable print label üç boyutlu nesne döndür etiket -->
An object you can turn around, from a description or from a photo of it.

1. **Say what the object is.** One single thing: a chair, a bottle, a toy. Slate Studio draws it first. <!-- [name=topic] -->
2. **Or bring a photo.** Choose one that shows the whole object, a little from the side. Its background is taken away. <!-- .dropzone -->
3. **Say if there is print on it.** For a bottle, a box or a can, tick “It has a label or print”. The sides that the photo does not show then come out clean. <!-- [name=label] -->
4. **Make it.** Then drag it to turn it, and scroll to come closer. <!-- .send -->

The download is a GLB file with its colours, for Blender, game engines, PowerPoint, web pages and shops. “Save this view” gives a PNG without a background from
the side you see. The same view goes on into a picture, a video, a poster or the library. “Turntable video” films it while it
turns round once: choose the shape, the length, and a colour or your own picture behind it.

The side in the photo looks as in the photo, print and all. The other sides are made up. When the model came out in another shape than the photo, as leaves and other fine
things do, print on it is garbled. A flat drawing stays flat. This needs the model TRELLIS.2.

## Music
<!-- music #/make/music -->
<!-- words: song lyrics tempo background instrument müzi şarkı beste söz enstrüman melodi -->
A song or a background for a film, from 5 to 240 seconds.

1. **Say what it should sound like.** A style, instruments, a mood. <!-- [name=topic] -->
2. **Set the length.** Tempo, key and time are optional. <!-- [name=musicseconds] -->
3. **Add lyrics if someone should sing.** Leave them empty for music without singing. <!-- [name=lyrics] -->
4. **Make it.** Order several versions and compare them. <!-- .send -->

## Voice
<!-- voice #/make/voice -->
<!-- words: speak speech read aloud record clone pronounce ses seslendir konuş oku kayıt kaydet telaffuz söyleniş klon -->
A text, spoken in a voice you describe or keep in your library.

1. **Write what should be said.** <!-- [name=topic] -->
2. **Choose who says it.** Take a voice from your library, or describe one: “a tired old sailor, hoarse”. “Use your own voice” records yours, or takes a recording. <!-- [name=voice] -->
3. **Say how.** Whispering, excited, afraid: a few words are enough. <!-- [name=how] -->
4. **Make it.** Listen, and make another version if it is not right yet. <!-- .send -->

To copy a voice from a recording, add it to the Library first. Use only voices you have permission for.

Is a name read wrongly? Open “How names are said” and write it the way it sounds, for example Slate as “Sleyt” for a Turkish voice. The list counts for every film, voice and dub. Subtitles keep the name as you wrote it.

## Dubbing
<!-- dub #/make/dub -->
<!-- words: translate language dubbing foreign dublaj çevir çeviri yabancı dil almanca ingilizce türkçe -->
A video or a recording in another language, in the voices of the people who speak in it: a film, a podcast, a radio spot.

1. **Choose the file.** It needs speech that can be understood. Music and sounds behind the voices stay. <!-- #dubform .dropzone -->
2. **Choose the new language.** <!-- [name=to] -->
3. **Confirm the voices.** Dub only voices you may use. <!-- [name=sure] -->
4. **Listen and translate.** Slate Studio writes down who says what and translates it. Then you can correct every line. <!-- #dubform .submit -->

Singing counts as a voice and is lost under the new lines. The lips do not follow the new language. Dubbing needs the model sets Dubbing and VoxCPM2 from the Models page.

## An open dub
<!-- lines #/make/dub -->
<!-- words: translation correct line speaker dublaj satır düzelt çeviri yanlış konuşmacı -->
The lines of one video or recording, with their translation.

1. **Read the lines.** Correct the translation where it is wrong. An empty translation keeps the original voice. <!-- #dublines -->
2. **Put the lines right.** Split a line where the cursor is, join it with the next, or take it out. Choose Somebody else when Slate Studio mixed two people up. <!-- #dublines .shapers -->
3. **Add what was not heard.** Stop the player there and press Add a line here. <!-- [data-act=dubadd] -->
4. **Make it.** Only then the new voices are put in. You can correct lines afterwards and make it again. <!-- #dubnow -->

Under Subtitles you get what is said as an SRT file, in both languages. When a name is read wrongly, open “How names are said”.

## Workflow
<!-- flow #/make/flow -->
<!-- words: comfyui workflow node json iş akışı akış düğüm -->
A workflow that you built or found for ComfyUI becomes a simple form here, and what it makes lands in Your work.

1. **Bring the file.** In ComfyUI choose File → Export Workflow (API), and drop that .json file here. A PNG that ComfyUI made with the workflow works too. <!-- #flowadd .dropzone -->
2. **Make a form of it.** Slate Studio reads which settings the workflow has. The file itself is not changed. <!-- #flowadd .submit -->
3. **Open it again.** Every workflow you bring stays in this list. <!-- #flowlist -->

A workflow may use all nodes that come with ComfyUI. Add-ons (custom nodes) and nodes of paid services do not run in Slate Studio, and it has to save a picture, a video, a sound or a 3D model. A file that was saved with Save instead of Export Workflow (API) cannot be read.

## An open workflow
<!-- form #/make/flow -->
<!-- words: workflow settings seed run iş akışı ayar form çalıştır tohum -->
The settings of one workflow, and what it made.

1. **Fill in the form.** What matters most stands first: words, pictures, models, sizes. “All settings” has the rest. When a model of the workflow is not on this computer, choose another one or get it on the Models page. <!-- #flowform -->
2. **Run it.** The seed is a new one each time, so every run looks different; type a number to get the same result again. <!-- #flowform .send -->
3. **Go on with the result.** Download it, or choose “Go on with it” to take it into another room or a film. The pen gives it a name. “Reuse settings” puts its settings back into the form. <!-- #result -->
4. **Use it as a model.** Say whether the workflow draws pictures or animates a picture. Slate Studio finds the fields for the words, the pictures, the size and the length; correct what is wrong. “Try it” makes one picture or a clip of about two seconds and shows what came out. Only what worked is kept. <!-- #flowrig -->

From then on it stands under “Your workflows” wherever a picture or video model is chosen: for a film (Look), for one scene (Picture, Movement), and under Picture and Video. Slate Studio never picks one by itself. A long scene is made in parts, each from the last picture of the one before. When the workflow makes sound, the scene has it, and Sound can mute it. A workflow that draws and has a place for a style add-on (LoRA) can also take those of a film: say what its model is, and the film offers the add-ons made for it. The one inside the workflow stays. In a scene with another picture model that the add-on does not go with, it is left out, and the scene says so. If a model file or a node is missing, the film says so by name before it draws anything.

The licence of the model in it is yours to read before you use the result for paid work. A workflow with a field that leads to a folder outside ComfyUI's own does not run.

## Your work
<!-- work #/work -->
<!-- words: delete deleted restore trash bin recover project series episode dizi bölüm favourite folder sil çöp geri getir kurtar proje klasör sırala ara bul favori yaptıklarım işlerim -->
Everything you made, in one place.

1. **Find something.** Search in the names, and in what you asked for or what a film is about. <!-- #seek -->
2. **Show one kind.** Films, videos, pictures, music and so on. Click something to open it. The three dots on it hold its menu: rename, download, favourite, project, delete, and for a film, a logo or a poster also “Make a copy”. <!-- #all -->
3. **Put them in order.** Newest first, oldest first or by name. You can also show only one project or one brand. <!-- .selects -->

A project keeps together what belongs together, like the film, poster and music of one client. Put things in from their three dots. Open the project here to rename it, download it, or “Make something for it”: until you press Stop, all you make goes in.

**A series.** Open a project and press “Make this a series”. It keeps who is in it, how each one looks now, the places and things, a preset and theme music. Whoever an episode shows comes in by itself, and into your library. “Episode 2” begins with all of that: hair that was cut in the last scene is still short. “What has happened so far” holds a few sentences for each episode. The writer adds them and reads them before the next one. What you write there yourself is never written over. A film keeps its own copies: when somebody is newer in the library, Cast in the film says so, and you compare, take it over or leave it.

To do one thing with many, click the round mark at the top left of a tile, then the others. Hold Shift to choose everything in between. The bar at the bottom works on all of them. Esc ends it.

What you delete can be brought back for 30 days: press Undo at once, or open “Recently deleted” here. Until then it takes space on your disk; “Delete all for good” frees it. The same holds for the library, brands, presets and workflows.

## Library
<!-- library #/library -->
<!-- words: character person people place room night rain light side view back ambience clothes hair older ill look reuse series karakter kişi insan mekan yer oda gece yağmur ışık arka taraf ortam sesi eşya kıyafet elbise saç yaşlı hasta görünüm kütüphane tekrar kullan dizi -->
People, places, things and voices to use again, in any film.

1. **Add someone or something.** A photo and a description; for a voice, a recording. You can record up to 29 seconds here. <!-- [data-act=entry] -->
2. **Use it again.** Open an entry to change it. “Sort this into fields” lets you change only the hair. “Another look” draws the same person with short hair, in a coat, ill or older; a place at night, in the rain or from the other side; the back of a thing. Each scene says which, under Picture. Tags help to find it. Choose “From your library” when you start a film or an ad. In an open film, choose “Add from the library” under Cast. The three dots rename, copy, delete or mark it, or choose several. <!-- #kept -->

A place can have a sound of its own, under “Sound of this place”: it runs on under every scene there. “Made up by Slate” marks a side that no picture shows; it is made once and then stays.

One large, clear face works best. For a recorded voice you confirm that you have permission. Films get a copy, so a change here does not change films you already made.

## Brands
<!-- brands #/brands -->
<!-- words: brand company colours corporate font website marka şirket firma renk kurumsal yazı tipi -->
A brand keeps a logo, colours, a lettering, a line, a voice and a kind of music together, so that all your films, ads and posters match.

1. **Make a brand.** Give it a name, then add the logo. Slate Studio takes the colours from the logo, and you can change them. <!-- [data-act=brandnew] -->
2. **Or take it from your website.** Choose “From your website” and give the address. Slate Studio reads the name and what the page says about you, and shows what could be the logo; you choose. <!-- [data-act=brandsite] -->
3. **Say what the writer should know.** Open the brand and write down what you sell and to whom, what is true about it, how you talk and which words you never use. The scripts, posters and posts of this brand follow it. <!-- [data-r=about] -->

Give it a voice too: choose one from your library, and it becomes the narrator of every film and ad in this brand. “Music in words” says what their music should sound like.

Open a brand to change it. You see at once how an end card and a poster look in it, and everything is saved by itself. A logo from the Logo room becomes a brand with “Make a brand of it”.

To use a brand, choose it when you start a film, an ad or a poster. In an open film the brands are under Text, in an open poster above the layout. The film gets the logo, the colours and the lettering of its titles, the line on its end card, the narrator’s voice and the kind of music, and its writer knows the brand. A voice you choose for a new film yourself comes first. Films and posters get copies: when you change or delete a brand, they stay as they are until you choose the brand again.

## Models
<!-- models #/models -->
<!-- words: download checkpoint lora civitai hugging disk space wan model indir yer aç yükle hesap anahtar -->
Models are the files that draw, film, speak and compose. They stay on your disk and work without the internet.

1. **Get what suits your computer.** This button downloads the models that fit your graphics card. <!-- #rig -->
2. **See what is there, and what else fits.** Installed shows the models you have, and newer versions of them. Find more shows what is popular on Civitai and Hugging Face and fits your card. Search, sort, or hide what you have. <!-- .tabs -->
3. **Files that need an account.** Civitai gives most files only to people with a free account. Make a key there and paste it here once: everything that waits for it starts. Your accounts are under Setup. <!-- #unlock -->
4. **Free up space.** Choose what you do not need and delete it. Files that another model needs stay. <!-- [data-act=freeup] -->

Slate Studio picks the version and file of a model that suit your card. “Paid on Civitai” means that its maker sells it there. “Not for ads”: its licence does not allow paid work. A video model you add must be a Wan 2.2 model that starts from a picture (I2V-A14B): two files, high and low, and Slate Studio downloads both. Choose it in a film under Look, or in the video room. LTX-2 video stands there too once installed: less than half the time, less true to the picture.

Newer versions are looked for once a day, or when you press “Look for newer versions now”. They come beside the old ones. The recommended sets get theirs with an update of Slate Studio.

A file that is longer or shorter than it should be is damaged, and gives broken pictures. Slate Studio does not use it: it stands at the top of Installed, where you download it again or delete it.

Some models fit your card, and Slate Studio still cannot use them. They stand together at the end of Installed, and each group says why. Where it can work, “Use it through a workflow” leads to the page Workflow, which says how. In Find more, Only what works here leaves them out of a search; switch it off to see them with the reasons.

A download goes on after a restart.

## Setup
<!-- setup #/setup -->
<!-- words: install begin backup phone mobile network laptop computer desktop shortcut disk move key api connect kur kurulum yedek telefon cep ağ bilgisayar masaüstü kısayol taşı bağla hesap -->
What Slate Studio needs to work: the picture engine (ComfyUI), models, and the writer (Ollama).

1. **Choose what to download.** “For my first film” is about 72 GB, “Everything” that suits your card up to 215 GB. <!-- #start -->
2. **Go from top to bottom.** Each line says whether it is ready. Only Ollama you install yourself, from ollama.com; then Slate Studio gets its model. A film from sentences needs it. <!-- #sheet -->
3. **Connect your accounts.** Paste the free keys of Civitai and Hugging Face here once. The page says whether they work, and then looks for more models that fit your card. Everything else works without them. <!-- #accounts -->
4. **Use another disk.** Move your films to it here. Below you can say where programs and models are. <!-- #filmsat -->
5. **Save a backup.** Your library, brands, presets, series, names and workflows as one file. Bring it back here, or drop it on any page: it only adds what is missing. <!-- #backup -->
6. **Use other devices.** Scan the code with a phone, or type it on another computer, and these pages open there. Off until you switch it on. Only your own devices can delete. Never open it to the internet: from elsewhere, use a VPN. <!-- #phones -->
7. **Connect other tools.** Claude, Cursor, n8n, Make or your own scripts can order videos and films. <!-- #connect -->

“Put Slate Studio on the desktop” makes a shortcut there and in the Start menu. Press it again after you have moved the folder of Slate Studio.

If Windows lacks something that the engines need, such as Microsoft’s C++ runtime or a newer driver for the graphics card, Setup says so at the top and leads you to it.

## Updating Slate Studio
<!-- renew #/setup -->
<!-- words: update version new upgrade güncelle sürüm yeni versiyon yükselt -->
Open Setup. When there is a new version, a yellow frame at the top says what has changed: press “Update Slate Studio”. It gets the new version from GitHub and starts again. Films, files, models and settings stay as they are. While something renders, it waits: update when it is done. Slate Studio asks GitHub only when you open Setup.

If a line says “Slate Studio was updated. It has to start again”, press “Start again”.

## How long it takes, and waiting
<!-- waiting #/work -->
<!-- words: slow long time takes queue wait faster hurry notify yavaş uzun sür bekle süre hızlı kaç dakika sıra bildir haber -->
The graphics card does one job at a time. You can order several things: they run one after another. The menu shows on every page what is being made; click it to see what waits, or to stop it. It says what was ordered on another device, and asks before you stop that. Slate Studio itself must keep running.

“Tell me” beside a running job lets Slate Studio tell you when a long job is done, also when you are in another program. A page of Slate Studio must stay open. You can turn it off again: click the engine lights (at the bottom of the menu; on a phone and in an open film at the top).

A film takes much longer than a picture. A shorter film, a smaller format and fewer pictures per second make it faster. The open film shows how long the rest takes. Enlarging the film to 1080p or 4K comes at the end.

## The engines and their lights
<!-- engines -->
<!-- words: light lights stop close quit exit shut gpu ışık kapat durdur motor çıkış ekran kartı -->
The lights Picture, Voice and Writer show the three engines. Click them to see their state, to stop them when another program needs the memory of the graphics card, or to update ComfyUI. A stopped engine starts again with the next job that needs it.

“Shut down Slate Studio” in the same window ends the program, its engines and the window they run in. It is the same as closing that window. Everything is saved, and downloads go on the next time.

Picture is ComfyUI, which makes pictures, videos, music and effects. Voice speaks. Writer is Ollama: it writes storyboards, checks pictures and answers questions here. When the writer is not running, start Ollama. Without it you can still start with a blank storyboard, but pictures are not checked.

## When something goes wrong
<!-- trouble #/setup -->
<!-- words: error crash problem broken fail wrong memory bug hata sorun çalışmıyor çöktü bozuk bellek dondu olmuyor kötü rapor -->
“The writer (Ollama) is not running”: start Ollama, or install it from ollama.com. Then this message goes away by itself.

“Slate Studio has stopped”: start it again with `start-slate.bat` or its shortcut. The page connects again and saves what you typed. The window that opens with it belongs to Slate Studio: closing it ends the program.

“Another program already uses the address”, in that window: Stable Diffusion WebUI and similar programs want the same port, 7860. Close the other one, or give Slate Studio another port to use both: on Windows press Windows+R, enter `setx SLATE_PORT 7980`, close the window of Slate Studio and start it again. On Linux and Mac start it with `SLATE_PORT=7980 ./start-slate.sh`. Phones and other tools then need the new address, which Setup shows.

“Low on memory: making room, then going on”: Slate Studio empties the memory of its picture and video models and starts the step it was at once more. You do not have to do anything.

“ComfyUI lost the graphics card”: this can happen after sleep or when the driver of the card starts again. Slate Studio has already started ComfyUI again and tried once more. Try again; if it stays, stop the engines with a click on the engine lights, then restart the computer.

“This computer was almost out of memory”: making room did not help. The message names the programs that use the most memory. Close them, or choose a smaller format or shorter scenes, and render again. What is finished is kept.

“The render was interrupted at scene 4 of 9”: Slate Studio or the computer stopped in the middle of the work, by a crash, a power cut or an update of Windows. What was finished is kept, and nothing starts by itself: open the film and press “Go on”, and only what is missing is made.

A note such as “needs FLUX.2 klein” means that a model is missing. Get it on the Models page.

If nothing here helps, make a report: click the engine lights (at the bottom of the menu; on a phone and in an open film at the top), then “Make a report”. It holds the state of the engines and the last lines of their logs. Read it, copy it, and give it to somebody who helps you, or write to the makers on GitHub. Slate Studio sends it nowhere by itself.

A weak scene: change its description and render it again, or choose an earlier take. Slate Studio checks every scene by itself and redoes weak ones; under Finish you can change that.

## Position, pose and movement of people
<!-- stage #/make/film -->
<!-- words: head neck chin nod tilt baş boyun kafa çene pose stand position arm place gesture poz duruş konum yerleştir kol bacak dur oturt ayakta hareket -->
Open a film and choose a scene. Under Picture, the button “Position and pose” opens the stage: what the camera sees, and a plan from above. Up to four people and things can stand on it.

To place somebody, drag them on the plan. “Turned” and “Looks” set where the body and the eyes point. To choose a pose, click the picture of the pose and search, for example for “phone”, “jab” or “yumruk”. For a fight there are punches, slips, a guard, being hit and going down. “Orthodox” boxes with the left foot in front, “southpaw” with the right one. A jab and a cross are there twice: as they land, with the arm still bent, and at full reach. To move one arm, one leg, the head or the upper body, drag its dot in the picture; “Nearer” and “Farther” move it toward the camera or away from it. The three sliders “Head turned to their left”, “Head tilted to their left” and “Head down” set the head on its own, as far as a neck goes; below zero it goes the other way. Then “Looks” moves only the eyes. “Take the pose from a photo” reads how somebody in a photo holds their body. This needs the pose reader from the Models page, a small download.

For a movement, choose something under “What happens until the end”, or place everyone a second time under “At the end”. The scene then moves from the first position to the last.

“What moves”, under Movement, says what happens in a scene.

To show the movement yourself, open Movement in the scene and choose a video under “Movement from a video”. Film yourself or somebody else, up to 30 seconds, with the whole body in the picture. The people in the scene then move the same way. With several people, the one on the left follows the one on the left. Lips do not follow the voice in such a scene. This needs SCAIL-2 from the Models page.

## What the model gets
<!-- told #/make/film -->
<!-- words: prompt exact words model told sent text rewrite istem komut modele giden metin ne söyleniyor -->
Slate Studio puts the words for a scene together from what you chose: what we see, the pose, the camera, the light and how everybody looks. To read them, open a scene and then “What the model gets”, at the bottom of Picture for the picture and of Movement for the video.

Click a name to go to where that part comes from. The pen says a part in your own words, and the cross leaves it out. This counts for this scene alone and changes nothing else in it. “Take it back” brings back the words of Slate Studio. When what you replaced changes later, your words stay and the list says so.

What stands on Automatic is not said at all: there the model decides.

## Text, captions, title and end card
<!-- text #/make/film -->
<!-- words: subtitle caption title logo end card credits altyazı alt yazı başlık yazı kapanış jenerik -->
Open a film, choose no scene, and open Text among the settings. There are captions in several styles and languages, an opening title, your logo and an end card. For subtitles as files (SRT), press Export.

With the model Dubbing, Slate Studio listens to the narrator, the characters and your own videos, so that Pop and Sing-along follow every spoken word. Without it, it guesses from how long the words are.

In an upright film, “Buttons of the apps” shows about where TikTok, Reels and Shorts put theirs. Captions stay out of all three, and what you see there is never drawn into the film.

Words on one scene are set in the scene itself, under Text.

## The look of the whole film
<!-- finish #/make/film -->
<!-- words: look tone colour color grade vintage cinematic black white görünüm renk ton sinematik siyah beyaz -->
Look of the whole film, under Finish, gives all scenes one tone: natural, warm, cool, vintage, or black and white. You see it at once, and no scene is rendered again.

## Voices and moving lips in a film
<!-- lips #/make/film -->
<!-- words: narrator dialogue speak talk lip mouth emotion pronounce own voice dudak ağız anlatıcı diyalog konuş replik duygu telaffuz ses -->
A scene is spoken by the narrator or by someone from the cast. Under Voice you choose the narrator and the language, under Cast the voice of every person, and in the scene, under Sound, the words and how they are said. In a film with dialogue the writer sets this from the story: who is ill, eats, runs or cries sounds like it, and a narrator stays steady. Click a word to change it, and press play below the words to hear an example. You can also use your own recording. With Drama 3 from the Models page they really sob, gasp, cough, shout and laugh; every recording is a little different, so record a line again if you do not like it. With ZONOS3-Mini, the narrator and every line without such a word sound clearer. If a voice sample in another language sounds slow or unclear, choose a word for how the line is said: then the other voice model speaks it.

When people talk to each other in one scene, press Add an answer under the first line. Every line has its own speaker, words and way of being said, and only a line you change is recorded again. A scene holds up to eight lines. Lips do not move yet in such a scene; for moving lips, give every speaker a scene of their own.

When a brand or a person is read wrongly, choose “How names are said” under Voice and write the name the way it sounds in the language of the film. Only the lines it stands in are spoken again with the next render.

The lips of a person follow the words when the model LTX-2 is installed. The person must be large enough in the picture. The camera stands almost still in such a scene.

## Make one sound again
<!-- sound #/make/film -->
<!-- words: again redo only one block layer track channel narrator character voice line effect version mute solo tekrar yeniden sadece yalnız katman kanal anlatıcı konuşma karakter efekt müzik sürüm sustur -->
Every kind of sound has its own channel on the timeline: Narrator, Characters, Effects, Your sounds and Music. Click a block and press “Another version”: only this line, these effects or the music is made again. The picture and all other sounds stay. The versions from before are listed under it; “Use” puts one back into the film, and nothing is made for that. A right click on a block offers the same.

One recording of effects can run on under several scenes. It is one block, and another version changes it in all of them. “Changed” on a block means that its words are different now, “Not made yet” that the next update of the film makes it. When the lips move with a line, another version may not match them until you make a new take.

M mutes a channel and S lets you hear only that one. Both are for listening and change nothing in the film. The button beside them sets the volume in the film. With the arrow keys you go from block to block and from channel to channel. On a phone you choose the channel by its name.

## Music and sound effects in a film
<!-- score #/make/film -->
<!-- words: soundtrack effect volume loud quiet noise mute müzi efekt ses düzey gürültü kıs sustur fon -->
Under Music, Slate Studio composes music that fits the scenes, or you upload your own. For sound effects, open a scene, choose Sound and say what is heard. When a scene continues the shot before it, its sound goes on too, and “Another version” changes it in all of these scenes. A place from the library can have a sound that runs on under all its scenes. At a cut to another place the sound changes with the picture. Set how loud voices, music and effects are under Finish.

## Exporting and downloading
<!-- export #/work -->
<!-- words: download save send share upload youtube tiktok reels instagram square short subtitle srt cover premiere resolve copy format dışa aktar indir paylaş gönder kare dikey kısa kapak altyazı kopya sürüm -->
Open a finished film and press Export. Download the film as it is, or make versions for TikTok, Reels, Shorts, Instagram, a square or YouTube, several at once. Everything else is a line below that opens, such as the zip for DaVinci Resolve and Premiere Pro. A film with changes must be updated first.

“Shorter versions” makes the film fit into 6, 15, 30 or 60 seconds. The writer chooses the scenes that matter and shortens the words; you see each version before it is made. Each one you choose becomes a film of its own beside this one, with the takes it already has. A scene in which lips move, or which you spoke yourself, keeps its words.

Under Subtitles you get what is said as a file (SRT) for YouTube or a player. Choose more languages and the writer translates it; the film itself stays as it is.

“Title, text and tags”, under For the post, has the writer write what stands beside the film on YouTube, TikTok or Instagram, in the language of the film; change it and copy it. “Cover picture” takes a picture out of the film: stop where it looks best, then save it, or make a poster with words of it. The text and the cover stay with the film. “Poster” makes one for you: choose a scene, and it gets the words from your script and the logo, lettering and brand of the film; the poster opens in the Poster room, where you can change it. Slate Studio does not upload anything for you.

“Everything in one zip” is for a client or your archive: the film, its versions for the platforms, the subtitles, the text for the post, the cover and the posters, in folders. Shorter versions, other openings and languages of the film can go in too, each in its own folder. A version with changes must be updated first.

Everything else has a download button under its result, and it is also under Your work.

The three dots beside the film's title have “Copy or save”. “Make a copy” gives a second film with the same scenes, takes, voices and music, for example for another format; the first one stays as it is. Choose a language there and the writer translates what is said and what is written on the picture. Read the lines of the copy, then press “Update film”: only the voices and the words are made again, and a scene is animated again only when its new line is longer than its take, or when lips move in it. Lines you recorded yourself stay in the old language. “Save the file” puts the whole film in one .slate file, as a backup or for another computer. To open such a file, drop it on any page or choose “Start from a file” on the first page. The models are not in it.

## Room on the disk
<!-- space #/work -->
<!-- words: disk full space free takes delete clean old storage gigabyte yer aç doldu dolu sil temizle eski çekim depolama -->
Before a render, Slate Studio looks whether the disk has room for it, and says how much it needs instead of stopping half-way.

“Free up space” under the three dots beside a film's title deletes the takes that this film does not show, the scenes you took out, and larger copies of clips that it does not need. You see first how much that frees. The film stays as it is, but these takes are gone for good, and what you changed before cannot be undone any more.

Whole films that you deleted take space for 30 days, until you empty “Recently deleted” under Your work. Models are the largest files: “Free up space” on the Models page deletes those you do not need.

## Client notes and approval
<!-- review #/work -->
<!-- words: client customer approve feedback comment note müşteri onay yorum geri bildirim not -->
Open a finished film, choose no scene, and open Notes. “Make the page” gives one file with the film in it. Your client opens it in a browser, writes notes at the right second, approves or asks for changes, and sends you the answer as text. “Paste an answer” puts every note on its scene; a message with times in it works too. Tick what is done.

## Privacy, licences and costs
<!-- private #/models -->
<!-- words: privacy private data internet cloud cost price free licence commercial sell paid paying gizli internet bulut veri ücret bedava lisans ticari para satabil yüklen -->
Slate Studio works on your computer. Your films, pictures, voices and questions are not sent to a server, unless you set up a writer that runs somewhere else. The internet is used to download models and programs, and to search for models.

Slate Studio is free (MIT licence). The models have licences of their own. LTX-2 is free below 10 million US dollars of yearly revenue, and Stable Audio 3 (sound effects) below 1 million. The Models page shows the licence of each model.
