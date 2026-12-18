# Anotación a ciegas para validar el juez

Rellena `anotar.csv`, la copia de `anotar_PLANTILLA.csv` (columnas `correctitud` y `fidelidad`). NO mires lo que dice el juez.
Etiquetas: correctitud `c`/`i` (correcta / incorrecta) y fidelidad `f`/`n` (fiel / no_fiel). Criterios completos: `src/evaluacion/guia-anotacion.md`.

---

## 1. d042 · comparativa

**Pregunta:** How does Norbert leave Hogwarts in the book compared to how Hagrid explains it in the film script?

**Referencia:** In the book Harry and Hermione carry him to the tower at night and Charlie Weasley's friends take him away on broomsticks, bound for Romania; in the script Hagrid simply tells them Dumbledore sent Norbert to a colony in Romania.
- Referencia, parte del libro: Charlie's four friends arrive on broomsticks at the tower at midnight, buckle Norbert into a harness and fly him away.
- Referencia, parte del guion: Hagrid tells Harry, Ron and Hermione that Norbert's gone: Dumbledore sent him off to live in a colony in Romania, and Hagrid worries the other dragons will be mean to him.

**Respuesta del sistema:** In the book, Norbert is sent away by Charlie and his friends using broomsticks, while in the film script, Hagrid explains that Dumbledore sent Norbert off to Romania to live in a colony. [hp1:book:ch14:c019], [hp1:script:sc165:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp1:book:ch14:c019` [HP1 - BOOK - Chapter 14: Norbert the Norwegian Ridgeback] Hagrid had Norbert packed and ready in a large crate. “He’s got lots o’ rats an’ some brandy fer the journey,” said Hagrid in a muffled voice. “An’ I’ve packed his teddy bear in case he gets lonely.” From inside the crate came ripping noises that sounded to Harry as though the teddy was having his head torn off. “Bye-bye, Norbert!” Hagrid sobbed, as Harry and Hermione covered the crate with the Invisibility Cloak and stepped underneath it themselves. “Mommy will never forget you!” How they managed to get the crate back up to the castle, they never knew. Midnight ticked nearer as they heaved Norbert up the marble staircase in the entrance hall and along the dark corridors. Up another staircase, then another — even one of Harry’s shortcuts didn’t make the work much easier. “Nearly there!” Harry panted as they reached the corridor beneath the tallest tower. Then a sudden movement ahead of them made them almost drop the crate. Forgetting that they were already invisible, they shrank into the shadows, staring at the dark outlines of two people grappling with each other ten feet away. A lamp flared. Professor McGonagall, in a tartan bathrobe and a hair net, had Malfoy by the ear. “Detention!” she shouted. “And twenty points from Slytherin! Wandering around in the middle of the night, how dare you —”
> `hp1:script:sc165:c001` [HP1 - SCRIPT] EXT. HAGRID'S HUT -MOMENTS LATER As Filch and the others reach the yard, they find Hagrid stringing a crossbow, Fang at his side. FILCH: A sorry lot this, Hagrid. I pity you. Filch squints, sees tears running down Hagrid's face. FILCH: Good god, man, you're not still on about that bloody dragon, are you? HAGRID: (to Harry, Ron, Hermione) Norbert's gone. Dumbledore's sent 'im off ter Romania ter live in a colony. HERMIONE: Well, that's good, isn't it? He'll be with his own kind. Better all around, don't you think? Especially for Fang. Hearing his name, a singed Fang beats his BANDAGED tail. HAGRID: But what if Norbert doesn't like Romania. What if the other dragons are mean to him? He's only a baby, after all. RON: A baby that breaths fire. Harry elbows Ron, silencing him. FILCH: For god's sake, pull yourself together, man. You're going into the Forest, after all. Got to have your wits about you. MALFOY: The Forest? But I thought that was just a joke. We can't go in the Forest. Students aren't allowed. And there's...werewolves. FILCH: (turning away) Oh, there's more'n werewolves in those trees, lad. You can be sure o' that.

---

## 2. d091 · referencia

**Pregunta:** In chapter 11 of the first book, how does Harry end up with the Snitch at the end of his debut match?

**Referencia:** He nearly swallows it: diving toward the ground he claps a hand to his mouth as if he were about to be sick, lands on all fours, coughs, and the golden Snitch falls into his hand.

**Respuesta del sistema:** Harry ends up with the Snitch after diving downward and catching it in his hand when he nearly fell off his broom due to an intentional block by Marcus Flint. [hp1:book:ch11:c017]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp1:book:ch11:c017` [HP1 - BOOK - Chapter 11: Quidditch] It was enough. Up in the air, Harry was suddenly able to clamber back on to his broom. “Neville, you can look!” Ron said. Neville had been sobbing into Hagrid’s jacket for the last five minutes. Harry was speeding toward the ground when the crowd saw him clap his hand to his mouth as though he was about to be sick — he hit the field on all fours — coughed — and something gold fell into his hand. “I’ve got the Snitch!” he shouted, waving it above his head, and the game ended in complete confusion. “He didn’t catch it, he nearly swallowed it,” Flint was still howling twenty minutes later, but it made no difference — Harry hadn’t broken any rules and Lee Jordan was still happily shouting the results — Gryffindor had won by one hundred and seventy points to sixty. Harry heard none of this, though. He was being made a cup of strong tea back in Hagrid’s hut, with Ron and Hermione. “It was Snape,” Ron was explaining, “Hermione and I saw him. He was cursing your broomstick, muttering, he wouldn’t take his eyes off you.” “Rubbish,” said Hagrid, who hadn’t heard a word of what had gone on next to him in the stands. “Why would Snape do somethin’ like that?”

---

## 3. d050 · comparativa

**Pregunta:** How does Hermione introduce the Polyjuice Potion in the book compared to the film script?

**Referencia:** In both Hermione finds the Polyjuice Potion in the library book and explains it will let them turn into Crabbe and Goyle. In the book the page is decorated with drawings of people halfway through transforming; in the script she reads it aloud from Moste Potente Potions and warns it is a very complicated potion.
- Referencia, parte del libro: Hermione finds the page headed The Polyjuice Potion, decorated with drawings of people halfway through transforming into other people.
- Referencia, parte del guion: Hermione, Harry and Ron huddle over Moste Potente Potions; she reads that properly brewed it lets the drinker take another's form, and Ron realizes they'd turn into Crabbe and Goyle, while she warns it is a very complicated potion.

**Respuesta del sistema:** In the book, Hermione introduces the Polyjuice Potion by mentioning it in a conversation with Harry and Ron, explaining its potential to transform them into Crabbe and Goyle to interrogate Malfoy [hp2:book:ch09:c029]. In the film script, Hermione shows Harry and Ron the book Moste Potente Potions and explains the potion's effects directly, emphasizing the complexity and ingredients required [hp2:script:sc064:c001].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch09:c029` [HP2 - BOOK - Chapter 9: The Writing on the Wall] “All right,” said Hermione coldly. “What we’d need to do is to get inside the Slytherin common room and ask Malfoy a few questions without him realizing it’s us.” “But that’s impossible,” Harry said as Ron laughed. “No, it’s not,” said Hermione. “All we’d need would be some Polyjuice Potion.” “What’s that?” said Ron and Harry together. “Snape mentioned it in class a few weeks ago —” “D’you think we’ve got nothing better to do in Potions than listen to Snape?” muttered Ron. “It transforms you into somebody else. Think about it! We could change into three of the Slytherins. No one would know it was us. Malfoy would probably tell us anything. He’s probably boasting about it in the Slytherin common room right now, if only we could hear him.” “This Polyjuice stuff sounds a bit dodgy to me,” said Ron, frowning. “What if we were stuck looking like three of the Slytherins forever?” “It wears off after a while,” said Hermione, waving her hand impatiently. “But getting hold of the recipe will be very difficult. Snape said it was in a book called Moste Potente Potions and it’s bound to be in the Restricted Section of the library.”
> `hp2:script:sc064:c001` [HP2 - SCRIPT] INT. LIBRARY - NIGHT In a dark nook, Harry, Ron and Hermione huddle round a book entitled Moste Potente Potions. The spotted pages are littered with DISTURBING ILLUSTRATIONS. HERMIONE: Here it is: 'The Polyjuice Potion. Properly brewed, the Polyjuice Potion allows the drinker to transform himself temporarily into the physical form of another...' RON: You mean, Harry and I drink some of this stuff and we turn into Crabbe and Goyle? HERMIONE: Yes. RON: Wicked! Malfoy'll tell us anything! HERMIONE: Exactly. But it's tricky. I've never seen a more complicated potion. Lacewing flies, leeches, fluxweed. And, of course, we'll need a bit of whoever we want to change into too. RON: Hang on now. I'm drinking nothing with Crabbe's toenails in it. HARRY: How long will it take to make? HERMIONE: A month. HARRY: A month? But if Malfoy is the heir of Slytherin... he could attack half the Muggle-borns in the school by then. HERMIONE: You didn't have to tell me that.

---

## 4. d056 · comparativa

**Pregunta:** How is the Marauder's Map introduced to Harry in the book compared to the film script?

**Referencia:** In both Harry is told to tap the map and say 'Mischief managed' so that it goes blank, and the map carries the credit of Messrs. Moony, Wormtail, Padfoot and Prongs. In the script Fred and George hand it over in the entrance hall, George activates it with 'I solemnly swear that I am up to no good' and they show Harry Dumbledore pacing in his study.
- Referencia, parte del libro: The map's text says Messrs. Moony, Wormtail, Padfoot and Prongs, Purveyors of Aids to Magical Mischief-Makers, are proud to present the Marauder's Map.
- Referencia, parte del guion: Fred hands over the map and tells Harry that when he is done he should tap it and say 'Mischief managed' otherwise anyone can read it.

**Respuesta del sistema:** In the book, Fred and George introduce the Marauder's Map to Harry by giving it to him after he expresses interest in it [hp3:book:ch10:c014]. In the script, Fred and George drop the map into Harry's hands in the entrance hall and quickly leave, with Fred saying, "I solemnly swear that I am up to no good" to activate it [hp3:script:sc073:c001].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch10:c014` [HP3 - BOOK - Chapter 10: The Marauder’s Map] “You’re winding me up,” said Harry, looking at the ragged old bit of parchment. “Oh, are we?” said George. He took out his wand, touched the parchment lightly, and said, “I solemnly swear that I am up to no good.” And at once, thin ink lines began to spread like a spider’s web from the point that George’s wand had touched. They joined each other, they crisscrossed, they fanned into every corner of the parchment; then words began to blossom across the top, great, curly green words, that proclaimed: Messrs. Moony, Wormtail, Padfoot, and Prongs Purveyors of Aids to Magical Mischief-Makers are proud to present The Marauder’s Map It was a map showing every detail of the Hogwarts castle and grounds. But the truly remarkable thing were the tiny ink dots moving around it, each labeled with a name in minuscule writing. Astounded, Harry bent over it. A labeled dot in the top left corner showed that Professor Dumbledore was pacing his study; the caretaker’s cat, Mrs. Norris, was prowling the second floor; and Peeves the Poltergeist was currently bouncing around the trophy room. And as Harry’s eyes traveled up and down the familiar corridors, he noticed something else. This map showed a set of passages he had never entered. And many of them seemed to lead —
> `hp3:script:sc073:c001` [HP3 - SCRIPT] INT. ENTRANCE HALL - DAY (MOMENTS LATER) The great doors open and Fred and George enter. The INVISIBILITY CLOAK drops and Harry is revealed, looking cross. Instantly, Fred slaps a WORN ROLL OF PARCHMENT into his hand. Harry unfurls it. Frowns. It's blank. HARRY: What's this rubbish? FRED: Rubbish he says. That there's the secret to our success. GEORGE: It's a wrench giving it to you, believe me. FRED: But we've decided your need's greater than ours. George, if you will... GEORGE: I solemnly swear that I am up to no good. George touches his wand to the parchment and INTRICATE INK LINES surface in the fiber of the paper, spread like veins. Harry reads the CURIOUS WORDS at the top: HARRY: 'Messrs Moony, Wormtail, Padfoot and Prongs are proud to present The Marauder's Map'...? GEORGE: Ah... Moony, Wormtail, Padfoot and Prongs. We owe them so much. HARRY: Hang on. This is Hogwarts! And that... No. Is that really...

---

## 5. d013 · factual-libro

**Pregunta:** In the book Harry Potter and the Chamber of Secrets, how did Mr. Weasley and Lucius Malfoy end up fighting in Flourish and Blotts?

**Referencia:** Lucius Malfoy mocked Mr. Weasley, pulling a battered second-hand book out of Ginny's cauldron and calling him a disgrace to the name of wizard, then sneered at the company he kept (the Grangers); Mr. Weasley threw himself at Mr. Malfoy, knocking him back into a bookshelf so that heavy spellbooks came crashing down on everyone.

**Respuesta del sistema:** Mr. Weasley and Lucius Malfoy ended up fighting in Flourish and Blotts when Mr. Malfoy insulted Mr. Weasley and his family, particularly regarding the company they keep and the Grangers. This led to Mr. Weasley throwing himself at Mr. Malfoy, resulting in a physical altercation. [hp2:book:ch04:c032]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch04:c032` [HP2 - BOOK - Chapter 4: At Flourish and Blotts] “Clearly,” said Mr. Malfoy, his pale eyes straying to Mr. and Mrs. Granger, who were watching apprehensively. “The company you keep, Weasley … and I thought your family could sink no lower —” There was a thud of metal as Ginny’s cauldron went flying; Mr. Weasley had thrown himself at Mr. Malfoy, knocking him backward into a bookshelf. Dozens of heavy spellbooks came thundering down on all their heads; there was a yell of, “Get him, Dad!” from Fred or George; Mrs. Weasley was shrieking, “No, Arthur, no!”; the crowd stampeded backward, knocking more shelves over; “Gentlemen, please — please!” cried the assistant, and then, louder than all — “Break it up, there, gents, break it up —” Hagrid was wading toward them through the sea of books. In an instant he had pulled Mr. Weasley and Mr. Malfoy apart. Mr. Weasley had a cut lip and Mr. Malfoy had been hit in the eye by an Encyclopedia of Toadstools. He was still holding Ginny’s old Transfiguration book. He thrust it at her, his eyes glittering with malice. “Here, girl — take your book — it’s the best your father can give you —” Pulling himself out of Hagrid’s grip he beckoned to Draco and swept from the shop.

---

## 6. d116 · factual-guion

**Pregunta:** In the film Harry Potter and the Prisoner of Azkaban, what does Hagrid make the three friends do in his hut before the execution, and what does he pull out of a flour tin?

**Referencia:** He makes Harry and Ron shake hands and Ron give Hermione a hug (which he calls the most pathetic hug he's ever seen); then he takes Scabbers, alive, out of a flour tin and tells Ron to keep a closer eye on his pets.

**Respuesta del sistema:** In the film, Hagrid makes Harry and Ron shake hands and Hermione and Ron give each other a hug before the execution. Hagrid then pulls out Scabbers from a flour tin. [hp3:script:sc108:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:script:sc108:c001` [HP3 - SCRIPT] INT. HAGRID'S HUT - LATER (LATE AFTERNOON/DUSK) Hagrid stands by the window watching Buckbeak. Harry and Ron sit. Hermione makes tea. HAGRID: Look at 'em. Loves the smell o' the trees when the wind blows... HARRY: I say we set him free. HAGRID: (shaking his head) They'd know I did it. And tha' would only get Dumbledore in trouble. Gonna come down, yeh know. Says he wants ter be with me when it... when it happens. Great man, Dumbledore. HERMIONE: We'll stay with you too, Hagrid. HAGRID: Yeh will not! Think I wan' yeh seein' a thing like this! No. Yeh'll drink yer tea an' be off. But before yeh do -- I wan' ter see you an' Ron shake hands, Harry. Ron and Harry exchange a glance, then look to Hagrid. HAGRID: Thin' I haven' seen 'ow it's bin betw'n you two? Go on now... Reluctantly, Harry and Ron extend their hands. Shake. HAGRID: Good. Now then. Ron, I wan' ter see you give Hermione a hug. HERMIONE/RON: What! HAGRID: Go on! You two've been at it all year. An' I'm sick o' it.

---

## 7. d069 · perturbada

**Pregunta:** why couldnt harry get thru the wall at the train station in the 2nd book

**Referencia:** Dobby had sealed the gateway to stop Harry from going to Hogwarts, and ironed his hands afterward as punishment.

**Respuesta del sistema:** Harry couldn't get through the wall at the train station because the barrier had sealed itself, preventing them from passing through. Dobby, the house-elf, had hidden and watched Harry, sealing the gateway to prevent him from entering the platform. [hp2:book:ch10:c024] [hp2:script:sc032B:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch10:c024` [HP2 - BOOK - Chapter 10: The Rogue Bludger] “Harry Potter came back to school,” he whispered miserably. “Dobby warned and warned Harry Potter. Ah sir, why didn’t you heed Dobby? Why didn’t Harry Potter go back home when he missed the train?” Harry heaved himself up on his pillows and pushed Dobby’s sponge away. “What’re you doing here?” he said. “And how did you know I missed the train?” Dobby’s lip trembled and Harry was seized by a sudden suspicion. “It was you!” he said slowly. “You stopped the barrier from letting us through!” “Indeed yes, sir,” said Dobby, nodding his head vigorously, ears flapping. “Dobby hid and watched for Harry Potter and sealed the gateway and Dobby had to iron his hands afterward” — he showed Harry ten long, bandaged fingers — “but Dobby didn’t care, sir, for he thought Harry Potter was safe, and never did Dobby dream that Harry Potter would get to school another way!” He was rocking backward and forward, shaking his ugly head. “Dobby was so shocked when he heard Harry Potter was back at Hogwarts, he let his master’s dinner burn! Such a flogging Dobby never had, sir. …” Harry slumped back onto his pillows. “You nearly got Ron and me expelled,” he said fiercely. “You’d better get lost before my bones come back, Dobby, or I might strangle you.”
> `hp2:script:sc032B:c001` [HP2 - SCRIPT] INT. KING'S CROSS Ron glances at the clock. RON: We better hurry. Harry nods, leans into his trolley and -- CRASH! -- hits the barrier and bounces back into Ron. A GUARD glowers. GUARD: What in blazes d'you two think you're doing? HARRY: Sorry. Lost control of the trolley. HARRY: (to Ron) Why can't we get through? RON: I dunno. The gateway's sealed itself for some reason. As Ron presses his ear to the barrier, the CLOCK CHIMES. HARRY: The train leaves at exactly eleven o'clock. We've missed it. RON: Can't hear a thing. RON: (a sudden thought) Harry. If we can't get through, maybe Mum and Dad can't get back. HARRY: Maybe we should go wait by the car. RON: The car!

---

## 8. d077 · perturbada

**Pregunta:** who made that map that insults snape when he tries to read it

**Referencia:** It was made by Messrs. Moony, Wormtail, Padfoot and Prongs; Moony presents his compliments to Snape and tells him to keep his abnormally large nose out of other people's business, and Prongs adds that Snape is an ugly git.

**Respuesta del sistema:** The Marauders (Moony, Wormtail, Padfoot, and Prongs) made the map that insults Snape when he tries to read it [hp3:book:ch14:c026].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch14:c026` [HP3 - BOOK - Chapter 14: Snape’s Grudge] “So!” said Snape, his long nostrils quivering. “Is this another treasured gift from Mr. Weasley? Or is it — something else? A letter, perhaps, written in invisible ink? Or — instructions to get into Hogsmeade without passing the dementors?” Harry blinked. Snape’s eyes gleamed. “Let me see, let me see … ,” he muttered, taking out his wand and smoothing the map out on his desk. “Reveal your secret!” he said, touching the wand to the parchment. Nothing happened. Harry clenched his hands to stop them from shaking. “Show yourself!” Snape said, tapping the map sharply. It stayed blank. Harry was taking deep, calming breaths. “Professor Severus Snape, master of this school, commands you to yield the information you conceal!” Snape said, hitting the map with his wand. As though an invisible hand were writing upon it, words appeared on the smooth surface of the map. “Mr. Moony presents his compliments to Professor Snape, and begs him to keep his abnormally large nose out of other people’s business.” Snape froze. Harry stared, dumbstruck, at the message. But the map didn’t stop there. More writing was appearing beneath the first. “Mr. Prongs agrees with Mr. Moony, and would like to add that Professor Snape is an ugly git.”

---

## 9. d144 · referencia

**Pregunta:** In chapter 3 of the first book, what does Dudley's new school uniform consist of, and what are the sticks supposedly for?

**Referencia:** The Smeltings uniform is a maroon tailcoat, orange knickerbockers and a flat straw hat called a boater; the boys also carry knobbly sticks for hitting each other while the teachers aren't looking, which is supposed to be good training for later life.

**Respuesta del sistema:** Dudley's new school uniform consists of maroon tailcoats, orange knickerbockers, and flat straw hats called boaters. The sticks, which the boys carry everywhere, are used for hitting each other while the teachers aren't looking, supposedly as good training for later life. [hp1:book:ch03:c004]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp1:book:ch03:c004` [HP1 - BOOK - Chapter 3: The Letters From No One] Harry seriously doubted this, but thought it best not to argue. He sat down at the table and tried not to think about how he was going to look on his first day at Stonewall High — like he was wearing bits of old elephant skin, probably. Dudley and Uncle Vernon came in, both with wrinkled noses because of the smell from Harry’s new uniform. Uncle Vernon opened his newspaper as usual and Dudley banged his Smelting stick, which he carried everywhere, on the table. They heard the click of the mail slot and flop of letters on the doormat. “Get the mail, Dudley,” said Uncle Vernon from behind his paper. “Make Harry get it.” “Get the mail, Harry.” “Make Dudley get it.” “Poke him with your Smelting stick, Dudley.” Harry dodged the Smelting stick and went to get the mail. Three things lay on the doormat: a postcard from Uncle Vernon’s sister Marge, who was vacationing on the Isle of Wight, a brown envelope that looked like a bill, and — a letter for Harry. Harry picked it up and stared at it, his heart twanging like a giant elastic band. No one, ever, in his whole life, had written to him. Who would? He had no friends, no other relatives — he didn’t belong to the library, so he’d never even got rude notes asking for books back. Yet here it was, a letter, addressed so plainly there could be no mistake:

---

## 10. d032 · factual-guion

**Pregunta:** In the second movie, how does Lockhart get knocked out in the Dueling Club scene with Snape?

**Referencia:** Snape casts Expelliarmus and a flash of scarlet light blasts Lockhart off his feet and into the wall behind him.

**Respuesta del sistema:** In the second movie, Lockhart gets knocked out when Snape casts the Disarming Charm "Expelliarmus," causing a dazzling flash of scarlet light that blasts Lockhart off his feet and into the wall. [hp2:script:sc070:c003]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:script:sc070:c003` [HP2 - SCRIPT] INT. GREAT HALL - DAY GILDEROY LOCKHART: As you can see, we are holding our wands in the accepted combative position. On the count of three, we will cast our first spells. Neither of us will be aiming to kill, of course. HARRY: (eyeing Snape) I wouldn't bet on that. GILDEROY LOCKHART: One-two-three -- SNAPE: Expelliarmus! A dazzling flash of SCARLET LIGHT bursts forth and BLASTS Lockhart off his feet and into the wall behind. HERMIONE: Do you think he's all right? HARRY/RON: Who cares? GILDEROY LOCKHART: (rising unsteadily) Well, there you have it. That was a Disarming Charm. As you see, I've lost my wand. GILDEROY LOCKHART: (as Hermione returns it) Ah, thank you, Miss Granger. Yes, an excellent idea to show them that, Professor Snape, but if you don't mind my saying so, it was very obvious what you were about to do. If I had wanted to stop you it would have been only too easy... SNAPE: Perhaps it would be prudent to first teach the students to block unfriendly spells, Professor. GILDEROY LOCKHART: An excellent suggestion, Professor Snape. Let's have a volunteer pair. Potter, Weasley, how about you?

---

## 11. d016 · factual-libro

**Pregunta:** In the third book, who replaced the Fat Lady as guardian of Gryffindor Tower after Sirius Black attacked her portrait, and what was he like?

**Referencia:** Sir Cadogan, a knight with a fat gray pony, who spent half his time challenging people to duels and the rest inventing ridiculously complicated passwords that he changed at least twice a day.

**Respuesta del sistema:** In the third book, Sir Cadogan replaced the Fat Lady as the guardian of Gryffindor Tower after Sirius Black attacked her portrait. Sir Cadogan was described as a tiny knight who spends half his time challenging people to duels and the rest thinking up complicated passwords that he changes at least twice a day. He is also considered a complete lunatic by some students. [hp3:book:ch09:c007], [hp3:script:sc063:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch09:c007` [HP3 - BOOK - Chapter 9: Grim Defeat] “Oh yes,” said Dumbledore coldly. “But I’m afraid no dementor will cross the threshold of this castle while I am headmaster.” Percy looked slightly abashed. Dumbledore left the hall, walking quickly and quietly. Snape stood for a moment, watching the headmaster with an expression of deep resentment on his face; then he too left. Harry glanced sideways at Ron and Hermione. Both of them had their eyes open too, reflecting the starry ceiling. “What was all that about?” Ron mouthed. The school talked of nothing but Sirius Black for the next few days. The theories about how he had entered the castle became wilder and wilder; Hannah Abbott, from Hufflepuff, spent much of their next Herbology class telling anyone who’d listen that Black could turn into a flowering shrub. The Fat Lady’s ripped canvas had been taken off the wall and replaced with the portrait of Sir Cadogan and his fat gray pony. Nobody was very happy about this. Sir Cadogan spent half his time challenging people to duels, and the rest thinking up ridiculously complicated passwords, which he changed at least twice a day. “He’s a complete lunatic,” said Seamus Finnigan angrily to Percy. “Can’t we get anyone else?” “None of the other pictures wanted the job,” said Percy. “Frightened of what happened to the Fat Lady. Sir Cadogan was the only one brave enough to volunteer.”
> `hp3:script:sc063:c001` [HP3 - SCRIPT] INT. GRYFFINDOR COMMON ROOM - MORNING The Fat Lady has been replaced by a PAINTING of a TINY KNIGHT (SIR CADOGAN). Stalking a bare stretch of grass as his PONY grazes nearby, he brandishes his sword wildly as a group of Gryffindors regard him warily. SIR CADOGAN: Who dares challenge Sir Cadogan! Back, you scurvy braggarts! You rogues! SEAMUS: He's barking mad! DEAN THOMAS: What d'you expect? After what happened to the Fat Lady, none of the other pictures would take the job. NEVILLE: But he keeps changing the password. Twice just this morning! I've taken to keeping a list. As Neville holds up a wrinkled piece of parchment, Harry, Ron and Hermione begin to exit. SIR CADOGAN: Farewell, comrades! If ever you have need of noble heart and steely sinew, call upon Sir Cadogan! RON: Yeah, we'll call you... if we ever need someone mental.

---

## 12. d037 · factual-guion

**Pregunta:** In the film, how do Harry and Hermione realize they need to throw stones through Hagrid's window while time-traveling?

**Referencia:** Earlier a jar shatters in the hut and a stone bounces off the back of Harry's head; later, from the same spot, Hermione grabs a stone and throws it through the open window, then a second that hits the back of Harry's head.

**Respuesta del sistema:** In the film, Harry and Hermione realize they need to throw stones through Hagrid's window when Hermione notices a jagged star-shaped stone on the ground and throws it through the window to alert Hagrid of their presence without being seen by Fudge's party. [hp3:script:sc125:c002]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:script:sc125:c002` [HP3 - SCRIPT] EXT. HAGRID'S HUT - PUMPKIN PATCH - LATE AFTERNOON/DUSK HERMIONE: (pointing inside) Harry, you're in Hagrid's hut right now. If you go bursting inside, you'll think you've gone mad. Awful things can happen when wizards meddle with time. We can't be seen. Hermione turns, watches Fudge and the others drawing closer. She frowns, glances into the hut. HERMIONE: Fudge is coming and... we're not leaving... why aren't we leaving? Just then... on the ground beside her... Hermione notices a JAGGED STAR-SHAPED STONE. Instantly, she grabs it, rises, and hurls it through the OPEN WINDOW. SMASH! The sound of a GLASS JAR SHATTERING is heard within the hut. HARRY: Are you mad? Hermione ignores him, swiftly whistling a second stone through the window and -- CONK! -- off the back of Harry's head. HARRY: That hurt. HERMIONE: Sorry. Crows begin to drop atop the roof. Fudge's party arrives, RAPS on the door. HERMIONE: C'mon. Any minute now we're going to be coming out the back door.

---

## 13. d072 · perturbada

**Pregunta:** why did lockhart lose his memory at the end when he tried to wipe theirs

**Referencia:** He raised Ron's Spellotaped wand to cast Obliviate on Harry and Ron, but the wand exploded like a small bomb and the backfire hit Lockhart.

**Respuesta del sistema:** Lockhart's memory charm backfired and hit him instead of Harry and Ron. This caused him to lose his memory. [hp2:book:ch17:c028] [hp2:script:sc130:c003]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch17:c028` [HP2 - BOOK - Chapter 17: The Heir of Slytherin] Fawkes had swooped through the gap after Ginny. “He’s Dumbledore’s,” said Harry, squeezing through himself. “How come you’ve got a sword?” said Ron, gaping at the glittering weapon in Harry’s hand. “I’ll explain when we get out of here,” said Harry with a sideways glance at Ginny, who was crying harder than ever. “But —” “Later,” Harry said shortly. He didn’t think it was a good idea to tell Ron yet who’d been opening the Chamber, not in front of Ginny, anyway. “Where’s Lockhart?” “Back there,” said Ron, still looking puzzled but jerking his head up the tunnel toward the pipe. “He’s in a bad way. Come and see.” Led by Fawkes, whose wide scarlet wings emitted a soft golden glow in the darkness, they walked all the way back to the mouth of the pipe. Gilderoy Lockhart was sitting there, humming placidly to himself. “His memory’s gone,” said Ron. “The Memory Charm backfired. Hit him instead of us. Hasn’t got a clue who he is, or where he is, or who we are. I told him to come and wait here. He’s a danger to himself.”
> `hp2:script:sc130:c003` [HP2 - SCRIPT] INT. GIRLS' BATHROOM - NIGHT Harry points his wand at Lockhart, then the opening. GILDEROY LOCKHART: Now, boys. What good will it do? RON: A bloody lot of good if it's a two-hundred-foot drop onto jagged rocks. Lockhart steps grimly to the dark, gaping hole. Ron gives him a shove and he topples headfirst and out of sight. They wait. Finally... GILDEROY LOCKHART (O.S.): It's really quite filthy down here. HARRY: All right. Let's go. MOANING MYRTLE: Oh, Harry... if you die down there, you're welcome to share my toilet. HARRY: Thanks, Myrtle. Harry turns. Jumps. Seconds later, Ron follows.

---

## 14. d111 · factual-libro

**Pregunta:** In the third book, how had Hermione worked out that Lupin was a werewolf?

**Referencia:** She had known since doing Snape's essay: she checked the lunar chart and saw Lupin was always ill at the full moon, and she also realized the boggart turned into the moon when it faced him.

**Respuesta del sistema:** Hermione worked out that Lupin was a werewolf because she did Professor Snape's essay and realized what Lupin's symptoms meant. [hp3:book:ch17:c021]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch17:c021` [HP3 - BOOK - Chapter 17: Cat, Rat, and Dog] “Not at all up to your usual standard, Hermione,” he said. “Only one out of three, I’m afraid. I have not been helping Sirius get into the castle and I certainly don’t want Harry dead. …” An odd shiver passed over his face. “But I won’t deny that I am a werewolf.” Ron made a valiant effort to get up again but fell back with a whimper of pain. Lupin made toward him, looking concerned, but Ron gasped, “Get away from me, werewolf!” Lupin stopped dead. Then, with an obvious effort, he turned to Hermione and said, “How long have you known?” “Ages,” Hermione whispered. “Since I did Professor Snape’s essay. …” “He’ll be delighted,” said Lupin coolly. “He assigned that essay hoping someone would realize what my symptoms meant. … Did you check the lunar chart and realize that I was always ill at the full moon? Or did you realize that the boggart changed into the moon when it saw me?” “Both,” Hermione said quietly. Lupin forced a laugh. “You’re the cleverest witch of your age I’ve ever met, Hermione.” “I’m not,” Hermione whispered. “If I’d been a bit cleverer, I’d have told everyone what you are!”

---

## 15. d063 · comparativa

**Pregunta:** How does Hagrid let slip Nicolas Flamel's name in the book compared to the film script?

**Referencia:** In both Hagrid accidentally lets slip that what Fluffy guards is a secret between Dumbledore and Nicolas Flamel. In the script he adds that he bought Fluffy from an Irish bloke and lent him to Dumbledore.
- Referencia, parte del libro: Hagrid, after saying how do you know about Fluffy, lets slip that what the dog guards is between Professor Dumbledore and Nicolas Flamel.
- Referencia, parte del guion: Hagrid explains that Fluffy is his, bought off an Irish bloke and lent to Dumbledore to guard something, then says it's top secret.

**Respuesta del sistema:** In the book, Hagrid lets slip Nicolas Flamel's name when Harry, Ron, and Hermione are discussing the three-headed dog Fluffy and Snape's intentions. Hermione asks Hagrid if he would like to tell them and save them the trouble of searching, to which Hagrid responds, "I’m sayin’ nothin’," but the context implies he has already revealed the name of Nicolas Flamel in their conversation about what Fluffy is guarding [hp1:book:ch12:c005].

In the film script, Hagrid lets slip Nicolas Flamel's name when Harry asks him about Fluffy, and Hagrid says, "What that dog's guardin' is strictly betw'n Professor Dumbledore and Nicolas Flamel—" [hp1:script:sc143:c001].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp1:book:ch12:c005` [HP1 - BOOK - Chapter 12: The Mirror Of Erised] “Just one,” said Hermione. “And that reminds me — Harry, Ron, we’ve got half an hour before lunch, we should be in the library.” “Oh yeah, you’re right,” said Ron, tearing his eyes away from Professor Flitwick, who had golden bubbles blossoming out of his wand and was trailing them over the branches of the new tree. “The library?” said Hagrid, following them out of the hall. “Just before the holidays? Bit keen, aren’t yeh?” “Oh, we’re not working,” Harry told him brightly. “Ever since you mentioned Nicolas Flamel we’ve been trying to find out who he is.” “You what?” Hagrid looked shocked. “Listen here — I’ve told yeh — drop it. It’s nothin’ to you what that dog’s guardin’.” “We just want to know who Nicolas Flamel is, that’s all,” said Hermione. “Unless you’d like to tell us and save us the trouble?” Harry added. “We must’ve been through hundreds of books already and we can’t find him anywhere — just give us a hint — I know I’ve read his name somewhere.” “I’m sayin’ nothin’,” said Hagrid flatly.
> `hp1:script:sc143:c001` [HP1 - SCRIPT] EXT. HOGWARTS GROUNDS - LATER - DAY Harry, Ron, and Hermione walk with Hagrid towards his home, a WOODEN HUT on the edge of the Dark Forest. HAGRID: Rubbish! Why would Snape put a curse on Harry's broom? HARRY: Who knows? Why was he trying to get past that three-headed dog on Halloween? HAGRID: How do you know about Fluffy? RON: Fluffy? HERMIONE: That thing has a name? HAGRID: 'Course he's got a name. He's mine. Bought him off an Irish bloke I met in the Pub las' year. Lent him to Dumbledore to guard the... HARRY: Yes? HAGRID: Don' be askin' me anymore. That's top secret, that is. HARRY: But Hagrid, whatever Fluffy's guarding, Snape's trying to steal it. HAGRID: Codswallop! Snape's a Hogwart's teacher. HERMIONE: Hogwarts teacher or not, I know a jinx when I see one, Hagrid. I've read all about them. You've got to keep eye contact, and Snape wasn't blinking. HAGRID: Now listen to me, all three of yeh— yer meddlin' in things that shouldn't be meddled. It's dangerous. What that dog's guardin' is strictly betw'n Professor Dumbledore and Nicolas Flamel— Hagrid stops, furious with himself, then turns for his hut, where FANG, an enormous black boarhound, greets him. HARRY: Nicolas Flamel. Why does that name sound familiar?

---

## 16. d017 · factual-libro

**Pregunta:** In the book Harry Potter and the Prisoner of Azkaban, what did Harry do during his days at the Leaky Cauldron before his third year started?

**Referencia:** He ate breakfast at the Leaky Cauldron each morning, then opened the archway into Diagon Alley and spent the long sunny days exploring the shops and eating at cafes.

**Respuesta del sistema:** Harry spent his days at the Leaky Cauldron eating breakfast, exploring shops, finishing his homework, and eating sundaes outside cafes [hp3:book:ch04:c001].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch04:c001` [HP3 - BOOK - Chapter 4: The Leaky Cauldron] It took Harry several days to get used to his strange new freedom. Never before had he been able to get up whenever he wanted or eat whatever he fancied. He could even go wherever he pleased, as long as it was in Diagon Alley, and as this long cobbled street was packed with the most fascinating wizarding shops in the world, Harry felt no desire to break his word to Fudge and stray back into the Muggle world. Harry ate breakfast each morning in the Leaky Cauldron, where he liked watching the other guests: funny little witches from the country, up for a day’s shopping; venerable-looking wizards arguing over the latest article in Transfiguration Today; wild-looking warlocks; raucous dwarfs; and once, what looked suspiciously like a hag, who ordered a plate of raw liver from behind a thick woollen balaclava. After breakfast Harry would go out into the backyard, take out his wand, tap the third brick from the left above the trash bin, and stand back as the archway into Diagon Alley opened in the wall. Harry spent the long sunny days exploring the shops and eating under the brightly colored umbrellas outside cafes, where his fellow diners were showing one another their purchases (“it’s a lunascope, old boy — no more messing around with moon charts, see?”) or else discussing the case of Sirius Black (“personally, I won’t let any of the children out alone until he’s back in Azkaban”). Harry didn’t have to do his homework under the blankets by flashlight anymore; now he could sit in the bright sunshine outside Florean Fortescue’s Ice Cream Parlor, finishing all his essays with occasional help from Florean Fortescue himself, who, apart from knowing a great deal about medieval witch burnings, gave Harry free sundaes every half an hour.

---

## 17. d076 · perturbada

**Pregunta:** what did lupin say about how he got the flying dementor thing on the train to back off

**Referencia:** He said there are certain defenses one can use, but that there was only one dementor on the train and the more there are, the harder it is to resist.

**Respuesta del sistema:** Professor Lupin said, “There are — certain defenses one can use,” when Harry asked about how he got the dementor on the train to back off [hp3:book:ch10:c008]. In the script, he mentions muttering something and a silvery thing shot out of his wand at the dementor, causing it to turn around and glide away [hp3:script:sc032:c003].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch10:c008` [HP3 - BOOK - Chapter 10: The Marauder’s Map] “The fortress is set on a tiny island, way out to sea, but they don’t need walls and water to keep the prisoners in, not when they’re all trapped inside their own heads, incapable of a single cheerful thought. Most of them go mad within weeks.” “But Sirius Black escaped from them,” Harry said slowly. “He got away. …” Lupin’s briefcase slipped from the desk; he had to stoop quickly to catch it. “Yes,” he said, straightening up, “Black must have found a way to fight them. I wouldn’t have believed it possible. … Dementors are supposed to drain a wizard of his powers if he is left with them too long. …” “You made that dementor on the train back off,” said Harry suddenly. “There are — certain defenses one can use,” said Lupin. “But there was only one dementor on the train. The more there are, the more difficult it becomes to resist.” “What defenses?” said Harry at once. “Can you teach me?” “I don’t pretend to be an expert at fighting dementors, Harry … quite the contrary. …” “But if the dementors come to another Quidditch match, I need to be able to fight them —” Lupin looked into Harry’s determined face, hesitated, then said, “Well … all right. I’ll try and help. But it’ll have to wait until next term, I’m afraid. I have a lot to do before the holidays. I chose a very inconvenient time to fall ill.”
> `hp3:script:sc032:c003` [HP3 - SCRIPT] INT. TRAIN COMPARTMENT - SAME TIME - DUSK HERMIONE: Harry? Harry, are you all right? Hermione's troubled face hovers above him. He nods. Sits up. Ron -- pale, nervous -- extends his hand. Harry's glasses. HARRY: Thanks. Harry slips them on. Discovers the cold sweat glazing his brow. SNAP! Professor Lupin breaks a ragged triangle of CHOCOLATE off the SLAB in his hands. Holds it out. PROFESSOR LUPIN: Chocolate. Eat. It'll help. HARRY: What was that -- that thing? PROFESSOR LUPIN: A Dementor. One of the guards of Azkaban. It's gone now. Harry frowns in confusion. HERMIONE: It was searching the train, Harry. For Sirius Black. PROFESSOR LUPIN: I need to have a word with the driver. Excuse me. PROFESSOR LUPIN: (the chocolate) Eat. It'll help. As he leaves, Harry turns to Ron and Hermione. HARRY: What happened to me? RON: Well, you sort of went... rigid. We thought maybe you were having a fit or something. HARRY: And did either of you? You know... pass out? RON: No. I felt... weird. Like I'd never be cheerful again. But... no. Harry turns to Hermione. She shakes her head. HERMIONE: I was trembling. Cold. But then... Professor Lupin made it go away... HARRY: But someone was screaming. A woman. Hermione and Ron glance nervously at each other. HERMIONE: No one was screaming, Harry. Harry looks to the window and we PUSH IN ON his REFLECTION. It becomes a GLIMMERING PUDDLE and...

---

## 18. d035 · factual-guion

**Pregunta:** In the film Harry Potter and the Prisoner of Azkaban, what happens to Harry's Nimbus 2000 during the stormy Quidditch match with the Dementors?

**Referencia:** It is tossed end over end by the currents and then drops right into the Whomping Willow while Harry falls through the clouds past the Dementors.

**Respuesta del sistema:** During the stormy Quidditch match with the Dementors, Harry's Nimbus 2000 is blown away and lands in the Whomping Willow. [hp3:script:sc069:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:script:sc069:c001` [HP3 - SCRIPT] INT. HOSPITAL WING - DAY As Harry edges up against his pillow, we see a NURSE in the b.g., removing the SPOKES of an umbrella from a Hufflepuff player's neck. Harry doesn't look so good himself. HARRY: Brilliant. FRED: Gave us a right good scare, mate. HARRY: What happened? RON: You fell off your broom. HARRY: Really? I meant the match. Who won? Silence. Uncomfortable glances. HERMIONE: No one blames you, Harry. The Dementors aren't meant to come on the grounds. Dumbledore was furious. After he saved you, he sent them straight off. Harry nods grimly, stares at the RAIN LASHING the window. RON: There's something else you should know, Harry. Your Nimbus -- when it blew away? -- it sort of landed in the Whomping Willow. And well... He tips a BAG of SPLINTERED WOOD and TWISTED TWIGS onto the bed. As Harry stares, we hear a gentle WIND, then... PROFESSOR LUPIN (V.O.): I'm sorry about your broom, Harry. There's no chance of fixing it?

---

## 19. d113 · factual-guion

**Pregunta:** In the film Harry Potter and the Chamber of Secrets, how does Harry get free when Uncle Vernon grabs his ankle as he climbs into the flying car?

**Referencia:** Hedwig pecks the lock of her cage open, swoops out and hammers her beak into Uncle Vernon's hand; he roars and stumbles back, and Ron and George pull Harry up into the car.

**Respuesta del sistema:** In the film, Fred and George pull Harry while Ron holds onto his hand, and Hedwig pecks Uncle Vernon's hand, allowing Harry to slip free and be pulled into the car. [hp2:script:sc017:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:script:sc017:c001` [HP2 - SCRIPT] INT./EXT. HARRY'S BEDROOM/THE CAR - MOMENTS LATER Harry pushes the trunk over the sill into the Anglia's boot, then scrambles through the window himself, when... SQUAWK! HARRY: Hedwig! Harry clambers back, grabs Hedwig's cage, swings it onto the ledge, when... BAM! The bedroom door CRASHES OPEN. UNCLE VERNON: Petunia! He's getting away! As Harry leaps for the windowsill, Uncle Vernon CHARGES FORWARD and SNATCHES his ankle. Harry tumbles into the darkness, one hand gripping Hedwig's cage, the other reaching out and... CATCHING Ron's at the last possible second. Uncle Vernon puts both hands to Harry's ankle, pulls harder. Ron braces himself, pulls back. Harry hangs, stretched high over the lawn, directly above the mangled steel bars. CLOSEUP: Harry's hand begins to slip from Ron's fingers. INSIDE OF CAGE: Hedwig PECKS feverishly at the LOCK. CLOSE-UP: Ron. PANICKED. RON: Hold on, Harry! UNCLE VERNON: Oh no, boy! You and that bloody pigeon aren't going anywhere! CLOSE-UP: Harry's hand begins to slip away from Ron's. INSIDE OF CAGE: Hedwig PECKS HARDER and... the CAGE OPENS. Hedwig SWOOPS into the sky, WHEELS BACK and hammers her beak into Uncle Vernon's hand. He ROARS, stumbles back and... Ron and George pull Harry into the air. RON: Put your foot down, Fred! Like a rocket, the Anglia sails into the stars. Harry glances back, sees Aunt Petunia and Dudley join Uncle Vernon at the window. As Hedwig races up, soaring just beyond the car window, Ron turns to Harry. RON: By the way, Harry. Happy Birthday. DISSOLVE TO:

---

## 20. d074 · perturbada

**Pregunta:** why was sirius black coming after harry at hogwarts or was he actually after the rat

**Referencia:** Sirius says he saw Peter in a newspaper picture at Hogwarts, close to Harry, and escaped to get him; he was after Peter, who he says was ready to strike and deliver the last Potter to Voldemort.

**Respuesta del sistema:** Sirius Black was after the rat, believing it to be Peter Pettigrew in disguise. [hp3:book:ch17:c025] [hp3:script:sc114:c008]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch17:c025` [HP3 - BOOK - Chapter 17: Cat, Rat, and Dog] “No one was with us!” said Harry. “And then I saw another dot, moving fast toward you, labeled Sirius Black. … I saw him collide with you; I watched as he pulled two of you into the Whomping Willow —” “One of us!” Ron said angrily. “No, Ron,” said Lupin. “Two of you.” He had stopped his pacing, his eyes moving over Ron. “Do you think I could have a look at the rat?” he said evenly. “What?” said Ron. “What’s Scabbers got to do with it?” “Everything,” said Lupin. “Could I see him, please?” Ron hesitated, then put a hand inside his robes. Scabbers emerged, thrashing desperately; Ron had to seize his long bald tail to stop him escaping. Crookshanks stood up on Black’s leg and made a soft hissing noise. Lupin moved closer to Ron. He seemed to be holding his breath as he gazed intently at Scabbers. “What?” Ron said again, holding Scabbers close to him, looking scared. “What’s my rat got to do with anything?” “That’s not a rat,” croaked Sirius Black suddenly. “What d’you mean — of course he’s a rat —” “No, he’s not,” said Lupin quietly. “He’s a wizard.” “An Animagus,” said Black, “by the name of Peter Pettigrew.”
> `hp3:script:sc114:c008` [HP3 - SCRIPT] INT. UPSTAIRS ROOM - SAME TIME PROFESSOR LUPIN: I thought so, too. Until you mentioned seeing Pettigrew on the Map. HARRY: The Map was lying then -- SIRIUS BLACK: The Map never lies. Pettigrew's alive. And he's right there. Black points at... Ron. Ron goes white with fear. RON: M-me? It's lunatic... SIRIUS BLACK: Not you, you idiot. Your rat. RON: Scabbers? Scabbers has been in my family for -- SIRIUS BLACK: (bitterly) Twelve years. A curiously long life for a common garden rat. He's missing a toe, isn't he? Black unfolds a dog-eared clipping from The Daily Prophet: it shows Ron in Egypt with his family, Scabbers on his shoulder. RON: So what? HARRY: All they could find of Pettigrew was his -- SIRIUS BLACK: Finger. Dirty coward cut it off so everyone would think he was dead. Then he transformed into a rat. Harry stares into Black's sunken eyes. Wanting to believe. Desperate to believe. Glances at Ron, his agonized face. Scabbers SQUIRMS VIOLENTLY. HARRY: Show me. Lupin and Black turn to Ron. He holds Scabbers protectively. RON: What are you going to do to him?

---

## 21. d134 · perturbada

**Pregunta:** who was ravenclaws seeker against harry in yr 3 n wat broom she had

**Referencia:** Cho Chang, a fourth year and the only girl on the Ravenclaw team; she rode a Comet Two Sixty.

**Respuesta del sistema:** Cho Chang was the Ravenclaw Seeker against Harry in Year 3 [hp3:book:ch13:c011]. The passage does not specify what broom she had.

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch13:c011` [HP3 - BOOK - Chapter 13: Gryffindor versus Ravenclaw] Harry took off his black school robes, removed his wand from his pocket, and stuck it inside the T- shirt he was going to wear under his Quidditch robes. He only hoped he wouldn’t need it. He wondered suddenly whether Professor Lupin was in the crowd, watching. “You know what we’ve got to do,” said Wood as they prepared to leave the locker rooms. “If we lose this match, we’re out of the running. Just — just fly like you did in practice yesterday, and we’ll be okay!” They walked out onto the field to tumultuous applause. The Ravenclaw team, dressed in blue, were already standing in the middle of the field. Their Seeker, Cho Chang, was the only girl on their team. She was shorter than Harry by about a head, and Harry couldn’t help noticing, nervous as he was, that she was extremely pretty. She smiled at Harry as the teams faced each other behind their captains, and he felt a slight lurch in the region of his stomach that he didn’t think had anything to do with nerves. “Wood, Davies, shake hands,” Madam Hooch said briskly, and Wood shook hands with the Ravenclaw Captain. “Mount your brooms … on my whistle … three — two — one —” Harry kicked off into the air and the Firebolt zoomed higher and faster than any other broom; he soared around the stadium and began squinting around for the Snitch, listening all the while to the commentary, which was being provided by the Weasley twins’ friend Lee Jordan.

---

## 22. d114 · factual-guion

**Pregunta:** In the film, when Mr. Weasley comes home to the Burrow complaining about his night, what does Ron explain about his father's job?

**Referencia:** Mr. Weasley says he has had nine raids; Ron explains his dad works at the Ministry of Magic in the Misuse of Muggle Artefacts Office, which deals with wizards bewitching things to drive Muggles mad, such as shrinking door keys (and that his dad loves Muggles).

**Respuesta del sistema:** In the film, when Mr. Weasley comes home to the Burrow complaining about his night, Ron explains that his father works at the Ministry of Magic in the Misuse of Muggle Artefacts Office [hp2:script:sc019:c003].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:script:sc019:c003` [HP2 - SCRIPT] INT. FRONT ROOM - THE BURROW - MOMENTS LATER HARRY: The Misuse of Muggle Artefacts...? RON: That's when wizards bewitch something to drive Muggles mad. Shrinking door keys, that kind of thing. Dad loves Muggles. Thinks they're fascinating. Mr. Weasley hangs up his cloak, turns. Blinks. MR. WEASLEY: Well now. Who are you? RON: Harry, sir. Harry Potter. MR. WEASLEY: Good Lord, are you really? Ron's told us all about you, of course. When did you get here? MRS. WEASLEY: (darkly) This morning. Your sons flew that enchanted car of yours to Surrey house and back last night. MR. WEASLEY: Did you now! How'd it go?! MR. WEASLEY: (catching his wife's eye) I... I mean... That was very wrong, boys. Very wrong indeed. So, Harry. You must know all about Muggles. Tell me, what exactly is the function of a parking meter? Harry is about to answer, when he notices an OWL (ERROL) soaring toward the kitchen window. To Harry's horror, the owl doesn't pull up. It just flies... SMACK!... into the glass. MRS. WEASLEY: That must be Errol with the post. Fetch him, will you, George?

---

## 23. d117 · factual-guion

**Pregunta:** In the third movie, what do Harry, Ron and Hermione see and hear from the trees as Buckbeak's sentence is carried out, and what makes Ron run off afterwards?

**Referencia:** As the clock tower bell tolls, they watch the executioner's axe rise above the trees and drop with a sickening chop while crows shriek; then Ron finds blood on his finger because Scabbers has bitten him, and he chases the rat as it runs away.

**Respuesta del sistema:** From the trees, Harry, Ron, and Hermione see Macnair and the execution party arrive at Hagrid's hut and hear Macnair ask where the beast is [hp3:script:sc110:c001]. They also hear Dumbledore speaking and then the axe's thud and Hagrid's sobs as Buckbeak is believed to have been executed [hp3:script:sc110:c001]. Ron runs off after Scabbers is bitten by something, which causes Ron to exclaim, "He bit me..." [hp3:script:sc110:c001].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:script:sc110:c001` [HP3 - SCRIPT] EXT. SUNDIAL GARDEN - DUSK (MOMENTS LATER) The trio slip silently into a stand of trees. Beyond them, Hagrid's hut glimmers desolately in the dying sun. High in the CLOCK TOWER, a BELL begins to TOLL. DING! DING! DING! The trio stops, fighting their tears. A QUARTET OF BLEAK SHADOWS files from the hut. One of the SHADOWS -- Dumbledore -- raises his hand and points, directing the attention of the others away from Buckbeak. Dumbledore speaks briefly -- unintelligible from this distance, then -- CAW! CAW! -- The crows SHRIEK excitedly and the Executioner separates from the others, disappears behind a LOW STAND OF TREES. DING! All goes very still. The wind loses its voice... DING! Sunlight kicks off the axe as it rises over the trees, INTO VIEW... DING! The ax hangs seemingly forever, etched against the sky, then drops from sight. A SICKENING CHOP! fouls the breeze and Ron and Harry stare toward the trees in numb disbelief. Hermione, face turned away, trembles... DING! The SUN sets, dropping behind the mountains in the distance. Hermione turns. Sees a frenzied spray of crows stain the bloody sky, their PRIMAL SHRIEKING rising like a curse. Slowly, Hermione's hand falls onto Ron's shoulder and CAMERA FALLS WITH her, CONTINUING DOWN the length of Ron's arm to his hand, where a DROP OF BLOOD hangs from his finger, drops like a tear... DING! Ron stares at his hand. At the blood running down his finger. RON: He bit me... His eyes shift. See Scabbers streaking away. HERMIONE: Ron! No! As Ron pelts after Scabbers, Harry and Hermione give chase.

---

## 24. d002 · factual-libro

**Pregunta:** In the book Harry Potter and the Philosopher's Stone, how did Mr. Dursley react when he saw people in cloaks in the streets on the day Voldemort disappeared?

**Referencia:** Mr. Dursley couldn't bear people who dressed in funny clothes; he thought it was a stupid new fashion, eyed them angrily and they made him uneasy.

**Respuesta del sistema:** Mr. Dursley felt uneasy and angry when he saw people in cloaks in the streets. He thought they were collecting for something and later worried about them, which made him think about his sister and her family, the Potters. [hp1:book:ch01:c006] [hp1:book:ch01:c004] [hp1:book:ch01:c007]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp1:book:ch01:c006` [HP1 - BOOK - Chapter 1: The Boy Who Lived] He’d forgotten all about the people in cloaks until he passed a group of them next to the baker’s. He eyed them angrily as he passed. He didn’t know why, but they made him uneasy. This bunch were whispering excitedly, too, and he couldn’t see a single collecting tin. It was on his way back past them, clutching a large doughnut in a bag, that he caught a few words of what they were saying. “The Potters, that’s right, that’s what I heard —” “— yes, their son, Harry —” Mr. Dursley stopped dead. Fear flooded him. He looked back at the whisperers as if he wanted to say something to them, but thought better of it. He dashed back across the road, hurried up to his office, snapped at his secretary not to disturb him, seized his telephone, and had almost finished dialing his home number when he changed his mind. He put the receiver back down and stroked his mustache, thinking … no, he was being stupid. Potter wasn’t such an unusual name. He was sure there were lots of people called Potter who had a son called Harry. Come to think of it, he wasn’t even sure his nephew was called Harry. He’d never even seen the boy. It might have been Harvey. Or Harold. There was no point in worrying Mrs. Dursley; she always got so upset at any mention of her sister. He didn’t blame her — if he’d had a sister like that … but all the same, those people in cloaks …
> `hp1:book:ch01:c004` [HP1 - BOOK - Chapter 1: The Boy Who Lived] It was now reading the sign that said Privet Drive — no, looking at the sign; cats couldn’t read maps or signs. Mr. Dursley gave himself a little shake and put the cat out of his mind. As he drove toward town he thought of nothing except a large order of drills he was hoping to get that day. But on the edge of town, drills were driven out of his mind by something else. As he sat in the usual morning traffic jam, he couldn’t help noticing that there seemed to be a lot of strangely dressed people about. People in cloaks. Mr. Dursley couldn’t bear people who dressed in funny clothes — the getups you saw on young people! He supposed this was some stupid new fashion. He drummed his fingers on the steering wheel and his eyes fell on a huddle of these weirdos standing quite close by. They were whispering excitedly together. Mr. Dursley was enraged to see that a couple of them weren’t young at all; why, that man had to be older than he was, and wearing an emerald- green cloak! The nerve of him! But then it struck Mr. Dursley that this was probably some silly stunt — these people were obviously collecting for something … yes, that would be it. The traffic moved on and a few minutes later, Mr. Dursley arrived in the Grunnings parking lot, his mind back on drills.
> `hp1:book:ch01:c007` [HP1 - BOOK - Chapter 1: The Boy Who Lived] There was no point in worrying Mrs. Dursley; she always got so upset at any mention of her sister. He didn’t blame her — if he’d had a sister like that … but all the same, those people in cloaks … He found it a lot harder to concentrate on drills that afternoon and when he left the building at five o’clock, he was still so worried that he walked straight into someone just outside the door. “Sorry,” he grunted, as the tiny old man stumbled and almost fell. It was a few seconds before Mr. Dursley realized that the man was wearing a violet cloak. He didn’t seem at all upset at being almost knocked to the ground. On the contrary, his face split into a wide smile and he said in a squeaky voice that made passersby stare, “Don’t be sorry, my dear sir, for nothing could upset me today! Rejoice, for You-Know-Who has gone at last! Even Muggles like yourself should be celebrating, this happy, happy day!” And the old man hugged Mr. Dursley around the middle and walked off. Mr. Dursley stood rooted to the spot. He had been hugged by a complete stranger. He also thought he had been called a Muggle, whatever that was. He was rattled. He hurried to his car and set off for home, hoping he was imagining things, which he had never hoped before, because he didn’t approve of imagination.

---

## 25. d150 · referencia

**Pregunta:** In scene 82 of the third film, what do McGonagall and Fudge tell Madam Rosmerta about Black and Pettigrew?

**Referencia:** McGonagall says that when the Potters went into hiding Black was one of the few who knew where they were and he told You-Know-Who. Rosmerta doubts it, but they explain that Pettigrew went looking for Black after the Potters died and Black destroyed him: only a finger was left.

**Respuesta del sistema:** In scene 82 of the third film, McGonagall and Fudge tell Madam Rosmerta that Pettigrew, who was a boy who always followed Black, went looking for Black after the Potters were killed. Black destroyed Pettigrew, leaving only a finger behind. Additionally, they reveal that Sirius Black is Harry Potter's godfather. [hp3:script:sc082:c001] [hp3:script:sc082:c002]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:script:sc082:c001` [HP3 - SCRIPT] INT. THREE BROOMSTICKS PUB - CARD ROOM - DAY ... and SNOW flutters off the sill of a HALF-OPEN WINDOW. McGonagall turns, frowning, and re-closes the door, harder this time, then joins Fudge and Rosmerta. HARRY'S POV SHIFTS FROM one TO the other as they speak. MADAM ROSMERTA: Come on then. Let's hear it. PROFESSOR McGONAGALL: Years ago, when Harry Potter's parents were marked for death, they went into hiding. Few knew where they were. One who did was black. And he told... MADAM ROSMERTA: You-Know-Who. I've heard this rot. It was all over The Daily Prophet back in the day. And I'll say now what I said then: Of all the boys I ran out of here, Black's the last who would've gone over to the dark side. Hearsay. That's all the Ministry had. Hearsay. CORNELIUS FUDGE: Ha! Tell that to Peter Pettigrew! MADAM ROSMERTA: Peter Pettigrew? PROFESSOR McGONAGALL: Little lump of a boy? Always tagging after Black and... MADAM ROSMERTA: I remember him. What's he got to do with it?
> `hp3:script:sc082:c002` [HP3 - SCRIPT] INT. THREE BROOMSTICKS PUB - CARD ROOM - DAY MADAM ROSMERTA: Peter Pettigrew? PROFESSOR McGONAGALL: Little lump of a boy? Always tagging after Black and... MADAM ROSMERTA: I remember him. What's he got to do with it? PROFESSOR McGONAGALL: After the Potters were killed, Pettigrew went looking for Black. And, unfortunately... found him. CORNELIUS FUDGE: Black was vicious. He didn't kill Pettigrew. He destroyed him. A finger. That's all that was left. A finger -- there's your hearsay. Rosmerta looks to McGonagall. She nods grimly. PROFESSOR McGONAGALL: Sirius Black may not have put his hands to the Potters, but he's the reason they're dead. And now he wants to finish what he started. MADAM ROSMERTA: Harry. McGonagall nods, then looks pained. CORNELIUS FUDGE: But that's not the worst of it. MADAM ROSMERTA: What could be worse? PROFESSOR McGONAGALL: This: Sirius Black was and remains today... Harry Potter's godfather. BLAM! The pub doors fly open, REVEAL Main Street, where Ron and Hermione wait, rubbing their hands against the chill. As they look down, CAMERA TILTS...

---

## 26. d019 · factual-libro

**Pregunta:** In the third book, how did the Quidditch final between Gryffindor and Slytherin end?

**Referencia:** Harry, on his Firebolt, raced Malfoy for the Snitch, knocked his arm away and caught it, so Gryffindor won the Quidditch Cup.

**Respuesta del sistema:** The context does not contain the explicit ending of the Quidditch final between Gryffindor and Slytherin. The passages describe parts of the match but do not state the final outcome.

**Pasajes citados (contra estos se juzga la fidelidad):**

> (ninguno)

---

## 27. d046 · comparativa

**Pregunta:** How do the book and the script handle Malfoy calling Hermione a Mudblood and Ron's attempt to curse him?

**Referencia:** In both Malfoy calls Hermione a 'filthy little Mudblood' and Ron's spell backfires, making him sick with slugs. In the book Ron's wand is Spellotaped and Ron explains to Harry and Hagrid that Mudblood is a very foul name for a Muggle-born; in the script Ron's cracked wand sends a bolt of light into his own stomach and he belches slugs while the others react in horror.
- Referencia, parte del libro: Malfoy spits 'you filthy little Mudblood' at Hermione; Ron's spell backfires and he is sick with slugs, and afterwards he explains to Harry that Mudblood is a really foul name for someone Muggle-born, used by pureblood snobs like Malfoy's family.
- Referencia, parte del guion: Draco calls Hermione a 'filthy little Mudblood', everyone reacts as if he said something horrific but Harry looks puzzled; Ron whips out his cracked wand and says 'Eat slugs', the spell hits Ron himself, and he belches slugs.

**Respuesta del sistema:** In the book and the script, Malfoy calls Hermione a "Mudblood" and Ron attempts to curse him. In the book, Ron pulls out his wand and yells at Malfoy, "You’ll pay for that one, Malfoy!" causing a loud bang and a jet of green light to shoot out of the wrong end of Ron's wand, hitting Ron himself in the stomach and sending him reeling backward. [hp2:book:ch07:c013] In the script, Ron points his cracked wand at Malfoy, saying "Eat slugs!" but a bolt of green light scissors out the wrong end of the wand, hitting Ron himself in the stomach. As he drops to the grass, Hermione runs to him. [hp2:script:sc045:c003]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch07:c013` [HP2 - BOOK - Chapter 7: Mudbloods and Murmurs] “Good, aren’t they?” said Malfoy smoothly. “But perhaps the Gryffindor team will be able to raise some gold and get new brooms, too. You could raffle off those Cleansweep Fives; I expect a museum would bid for them.” The Slytherin team howled with laughter. “At least no one on the Gryffindor team had to buy their way in,” said Hermione sharply. “They got in on pure talent.” The smug look on Malfoy’s face flickered. “No one asked your opinion, you filthy little Mudblood,” he spat. Harry knew at once that Malfoy had said something really bad because there was an instant uproar at his words. Flint had to dive in front of Malfoy to stop Fred and George jumping on him, Alicia shrieked, “How dare you!”, and Ron plunged his hand into his robes, pulled out his wand, yelling, “You’ll pay for that one, Malfoy!” and pointed it furiously under Flint’s arm at Malfoy’s face. A loud bang echoed around the stadium and a jet of green light shot out of the wrong end of Ron’s wand, hitting him in the stomach and sending him reeling backward onto the grass. “Ron! Ron! Are you all right?” squealed Hermione.
> `hp2:script:sc045:c003` [HP2 - SCRIPT] EXT. HOGWARTS - COURTYARD - DAY Everyone reacts as if Malfoy has said something horrific -- everyone save Harry, who looks puzzled. Instantly, Fred and George fly for Draco's throat. Oliver Wood holds them back. WOOD: Save it for the match. RON: You'll pay for that one, Malfoy! RON: (whips out his wand) Eat slugs! Ron points his cracked wand at Malfoy. PFFT! -- a BOLT of GREEN LIGHT scissors out the wrong end, hitting Ron himself in the stomach. As he drops to the grass, Hermione runs to him HERMIONE: Ron! Say something! Ron opens his mouth and... BELCHES. Hermione draws back, and watches a TRIO of SLUGS dribble out his mouth. The Slytherins CROW with LAUGHTER. Angrily, Ron rises, only to BELCH again. Fascinated, Colin Creevey runs up with his camera. COLIN: Wow! Can you hold him still, Harry?! HARRY: Get out of the way, Colin! HARRY: (to Hermione) Let's take him to Hagrid. He'll know what to do.

---

## 28. d020 · factual-libro

**Pregunta:** In the book, how did Crookshanks help Sirius Black get into Gryffindor Tower?

**Referencia:** Crookshanks stole the passwords into Gryffindor Tower from a boy's bedside table (Neville, who had lost his list) and gave them to Sirius.

**Respuesta del sistema:** In the book, Crookshanks helped Sirius Black get into Gryffindor Tower by stealing the passwords for him. [hp3:book:ch19:c010]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch19:c010` [HP3 - BOOK - Chapter 19: The Servant of Lord Voldemort] “He’s been scared of that mad cat!” said Ron, nodding toward Crookshanks, who was still purring on the bed. But that wasn’t right, Harry thought suddenly. … Scabbers had been looking ill before he met Crookshanks … ever since Ron’s return from Egypt … since the time when Black had escaped. … “This cat isn’t mad,” said Black hoarsely. He reached out a bony hand and stroked Crookshanks’s fluffy head. “He’s the most intelligent of his kind I’ve ever met. He recognized Peter for what he was right away. And when he met me, he knew I was no dog. It was a while before he trusted me. … Finally, I managed to communicate to him what I was after, and he’s been helping me. …” “What do you mean?” breathed Hermione. “He tried to bring Peter to me, but couldn’t … so he stole the passwords into Gryffindor Tower for me. … As I understand it, he took them from a boy’s bedside table. …” Harry’s brain seemed to be sagging under the weight of what he was hearing. It was absurd … and yet … “But Peter got wind of what was going on and ran for it. …” croaked Black. “This cat — Crookshanks, did you call him? — told me Peter had left blood on the sheets. … I supposed he bit himself. … Well, faking his own death had worked once. …”

---

## 29. d106 · factual-libro

**Pregunta:** In the second book, how was Harry punished after pretending to put a spell on Dudley in the garden on his birthday?

**Referencia:** Aunt Petunia knew he hadn't really done magic, but she swung a soapy frying pan at his head and gave him chores, with no food until he finished: cleaning the windows, washing the car, mowing the lawn, trimming the flowerbeds, pruning and watering the roses and repainting the garden bench (and spreading manure on the flower beds).

**Respuesta del sistema:** Harry was given work to do as punishment, including cleaning windows, washing the car, mowing the lawn, trimming the flowerbeds, pruning and watering the roses, and repainting the garden bench [hp2:book:ch01:c013]. He also had to go without food until he finished his tasks [hp2:book:ch01:c013].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch01:c013` [HP2 - BOOK - Chapter 1: The Worst Birthday] “You c-can’t — Dad told you you’re not to do m-magic — he said he’ll chuck you out of the house — and you haven’t got anywhere else to go — you haven’t got any friends to take you —” “Jiggery pokery!” said Harry in a fierce voice. “Hocus pocus — squiggly wiggly —” “MUUUUUUM!” howled Dudley, tripping over his feet as he dashed back toward the house. “MUUUUM! He’s doing you know what!” Harry paid dearly for his moment of fun. As neither Dudley nor the hedge was in any way hurt, Aunt Petunia knew he hadn’t really done magic, but he still had to duck as she aimed a heavy blow at his head with the soapy frying pan. Then she gave him work to do, with the promise he wouldn’t eat again until he’d finished. While Dudley lolled around watching and eating ice cream, Harry cleaned the windows, washed the car, mowed the lawn, trimmed the flowerbeds, pruned and watered the roses, and repainted the garden bench. The sun blazed overhead, burning the back of his neck. Harry knew he shouldn’t have risen to Dudley’s bait, but Dudley had said the very thing Harry had been thinking himself … maybe he didn’t have any friends at Hogwarts. …

---

## 30. d055 · comparativa

**Pregunta:** How does Lupin's Boggart lesson differ in the book and in the film script?

**Referencia:** In both Lupin teaches the Riddikulus charm and Neville faces the boggart. In both Neville's boggart is Snape, forced into his grandmother's clothes (a vulture hat and green dress in the book; a lace-trimmed dress, moth-eaten hat and crimson handbag in the script). In the script Lupin adds that laughter is what finishes a boggart and has the class practise the charm without wands first.
- Referencia, parte del libro: Lupin says the boggart will take Snape's form when it sees Neville and he must say Riddikulus while picturing his grandmother's clothes; Snape ends up in the vulture hat and green dress and Neville laughs as it bursts.
- Referencia, parte del guion: Lupin has the students say Riddikulus without wands, explains that laughter is what really finishes a Boggart, and calls Neville up to face it.

**Respuesta del sistema:** In the book, Lupin's Boggart lesson includes a detailed explanation of the Boggart's nature and the charm to repel it, with students taking turns to face the Boggart, including Neville who transforms Snape into his grandmother's clothes. [hp3:book:ch07:c016][hp3:book:ch07:c017][hp3:book:ch07:c025]

In the script, the lesson also includes Lupin explaining the Boggart's nature and the charm to repel it, but it focuses more on Neville's interaction with the Boggart, transforming Snape into a lace-trimmed dress, towering moth-eaten hat, and crimson handbag. [hp3:script:sc049:c002][hp3:script:sc049:c003]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch07:c016` [HP3 - BOOK - Chapter 7: The Boggart in the Wardrobe] “Nothing to worry about,” said Professor Lupin calmly because a few people had jumped backward in alarm. “There’s a boggart in there.” Most people seemed to feel that this was something to worry about. Neville gave Professor Lupin a look of pure terror, and Seamus Finnigan eyed the now rattling doorknob apprehensively. “Boggarts like dark, enclosed spaces,” said Professor Lupin. “Wardrobes, the gap beneath beds, the cupboards under sinks — I’ve even met one that had lodged itself in a grandfather clock. This one moved in yesterday afternoon, and I asked the headmaster if the staff would leave it to give my third years some practice. “So, the first question we must ask ourselves is, what is a boggart?” Hermione put up her hand. “It’s a shape-shifter,” she said. “It can take the shape of whatever it thinks will frighten us most.” “Couldn’t have put it better myself,” said Professor Lupin, and Hermione glowed. “So the boggart sitting in the darkness within has not yet assumed a form. He does not yet know what will frighten the person on the other side of the door. Nobody knows what a boggart looks like when he is alone, but when I let him out, he will immediately become whatever each of us most fears.
> `hp3:book:ch07:c017` [HP3 - BOOK - Chapter 7: The Boggart in the Wardrobe] “Couldn’t have put it better myself,” said Professor Lupin, and Hermione glowed. “So the boggart sitting in the darkness within has not yet assumed a form. He does not yet know what will frighten the person on the other side of the door. Nobody knows what a boggart looks like when he is alone, but when I let him out, he will immediately become whatever each of us most fears. “This means,” said Professor Lupin, choosing to ignore Neville’s small sputter of terror, “that we have a huge advantage over the boggart before we begin. Have you spotted it, Harry?” Trying to answer a question with Hermione next to him, bobbing up and down on the balls of her feet with her hand in the air, was very off-putting, but Harry had a go. “Er — because there are so many of us, it won’t know what shape it should be?” “Precisely,” said Professor Lupin, and Hermione put her hand down, looking a little disappointed. “It’s always best to have company when you’re dealing with a boggart. He becomes confused. Which should he become, a headless corpse or a flesh-eating slug? I once saw a boggart make that very mistake — tried to frighten two people at once and turned himself into half a slug. Not remotely frightening.
> `hp3:book:ch07:c025` [HP3 - BOOK - Chapter 7: The Boggart in the Wardrobe] The legless spider had vanished. For a second, everyone looked wildly around to see where it was. Then they saw a silvery-white orb hanging in the air in front of Lupin, who said, “Riddikulus!” almost lazily. Crack! “Forward, Neville, and finish him off!” said Lupin as the boggart landed on the floor as a cockroach. Crack! Snape was back. This time Neville charged forward looking determined. “Riddikulus!” he shouted, and they had a split second’s view of Snape in his lacy dress before Neville let out a great “Ha!” of laughter, and the boggart exploded, burst into a thousand tiny wisps of smoke, and was gone. “Excellent!” cried Professor Lupin as the class broke into applause. “Excellent, Neville. Well done, everyone. … Let me see … five points to Gryffindor for every person to tackle the boggart — ten for Neville because he did it twice … and five each to Hermione and Harry.” “But I didn’t do anything,” said Harry. “You and Hermione answered my questions correctly at the start of the class, Harry,” Lupin said lightly. “Very well, everyone, an excellent lesson. Homework, kindly read the chapter on boggarts and summarize it for me … to be handed in on Monday. That will be all.”
> `hp3:script:sc049:c002` [HP3 - SCRIPT] INT. LUPIN'S CLASSROOM - MORNING PROFESSOR LUPIN: Good. So much for the easy part. You see, the incantation alone is not enough. What really finishes a Boggart off is... laughter. You need to force it to assume a shape you find truly amusing. Neville, come up here, will you? Neville eyes the rattling wardrobe, steps forward queasily. PROFESSOR LUPIN: What would you say is the thing that frightens you most? NEVILLE: Profter... Snafpt... PROFESSOR LUPIN: Didn't catch that, Neville, sorry. NEVILLE: Professor Snape. Everyone LAUGHS good-naturedly. Lupin nods thoughtfully. PROFESSOR LUPIN: Hmmm... yes. Neville, I believe you live with your grandmother? NEVILLE: Yes, but I don't want the Boggart to turn into her either. PROFESSOR LUPIN: It won't. But I want you to picture her clothes, only her clothes, very clearly in your mind. Can you do that? NEVILLE: (closing his eyes) She carries a red handbag... PROFESSOR LUPIN: That's fine. We don't need to hear it. If you see it, we will. Now, when I open this wardrobe, Neville, here's what I want you to do...
> `hp3:script:sc049:c003` [HP3 - SCRIPT] INT. LUPIN'S CLASSROOM - MORNING NEVILLE: (closing his eyes) She carries a red handbag... PROFESSOR LUPIN: That's fine. We don't need to hear it. If you see it, we will. Now, when I open this wardrobe, Neville, here's what I want you to do... Lupin leans close to Neville, WHISPERS. Neville's eyes POP OPEN in shock. Consider Lupin uncertainly. PROFESSOR LUPIN: You can do this, Neville. Neville nods nervously, takes a deep breath. PROFESSOR LUPIN: Right then. Wand at the ready. One. Two. Three! SPARKS jet from Lupin's wand, strike the doorknob, and the wardrobe BURSTS OPEN. Instantly, Snape appears, eyes flashing hideously as he stalks forward. Neville backs away in fright. PROFESSOR LUPIN: Think, Neville. Think! NEVILLE: R-r-riddikulus! CRACK! Snape stumbles in a FLASH OF LIGHT and reappears... in a LONG, LACE-TRIMMED DRESS, TOWERING MOTH-EATEN HAT, and CRIMSON HANDBAG. Instantly, the class ROARS (except for Draco and his fellow Slytherins). Neville blinks, amazed, then slowly, grins himself. Lupin drops the needle on an OLD GRAMAPHONE. As a SCRATCHY RHUMBA fills the room, he points to Ron. PROFESSOR LUPIN: Ron! Forward!

---

## 31. d043 · comparativa

**Pregunta:** How does Harry receive his Nimbus 2000 in the book compared to the film script?

**Referencia:** In both the broomstick arrives in the Great Hall as a long package and Harry finds out it is a Nimbus Two Thousand. In the book a note from Professor McGonagall tells him not to open it at the table and says Oliver Wood will meet him that night; in the script Harry opens it and Ron identifies the broom while McGonagall looks on from across the room.
- Referencia, parte del libro: A long thin package carried by six screech owls arrives at breakfast with a note telling Harry not to open it at the table because it contains his new Nimbus Two Thousand and that Wood will meet him that night.
- Referencia, parte del guion: Harry opens the package and finds a sleek mahogany broomstick; Ron says it's a Nimbus Two Thousand, and Harry sees McGonagall across the room look his way and then turn away.

**Respuesta del sistema:** In the book, Harry receives a letter and a long, thin package delivered by owls at the Great Hall table, informing him about the Nimbus Two Thousand [hp1:book:ch10:c002]. In the script, Harry is sitting at the Great Hall table when an owl brings a long, thin package to him, revealing the Nimbus Two Thousand [hp1:script:sc141:c002].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp1:book:ch10:c002` [HP1 - BOOK - Chapter 10: Halloween] As the owls flooded into the Great Hall as usual, everyone’s attention was caught at once by a long, thin package carried by six large screech owls. Harry was just as interested as everyone else to see what was in this large parcel, and was amazed when the owls soared down and dropped it right in front of him, knocking his bacon to the floor. They had hardly fluttered out of the way when another owl dropped a letter on top of the parcel. Harry ripped open the letter first, which was lucky, because it said: DO NOT OPEN THE PARCEL AT THE TABLE. It contains your new Nimbus Two Thousand, but I don’t want everybody knowing you’ve got a broomstick or they’ll all want one. Oliver Wood will meet you tonight on the Quidditch field at seven o’clock for your first training session. Professor M. McGonagall Harry had difficulty hiding his glee as he handed the note to Ron to read. “A Nimbus Two Thousand!” Ron moaned enviously. “I’ve never even touched one.” They left the hall quickly, wanting to unwrap the broomstick in private before their first class, but halfway across the entrance hall they found the way upstairs barred by Crabbe and Goyle. Malfoy seized the package from Harry and felt it. “That’s a broomstick,” he said, throwing it back to Harry with a mixture of jealousy and spite on his face. “You’ll be in for it this time, Potter, first years aren’t allowed them.”
> `hp1:script:sc141:c002` [HP1 - SCRIPT] INT. GREAT HALL - DAY HARRY: Listen. The day I was at Gringotts, Hagrid took something out of one of the vaults. Said it was Hogwarts business. Very secret. HERMIONE: So you're saying... HARRY: That's what the dog's guarding. That's what Snape wants. RON: "But what's safer than Gringotts? HARRY: One place, according to Hagrid. Hogwarts. HERMIONE: Well, whatever it is, it must be really valuable. HARRY: Or really dangerous. Just then, an OWL beats into the room. HERMIONE: Bit early for mail, isn't it? HARRY: That's Hedwig. All watch as she swoops down with a LONG, THIN PACKAGE. Harry slips Hedwig a piece of his uneaten toast, strips open the parcel and finds, inside, a sleek mahogany BROOMSTICK. HARRY: It's a broomstick. RON: That's not a broomstick, Harry. That's a Nimbus Two Thousand. HARRY: But who...? Harry glances up, sees—far across the room--Professor McGonagall looking his way. Quickly, she turns away.

---

## 32. d049 · comparativa

**Pregunta:** How does Harry free Dobby in the book compared to the film script?

**Referencia:** In both Dobby is freed when his master Lucius Malfoy throws a sock that Harry slipped into the diary, which counts as giving him clothes. In the book Dobby cries that he got a sock and is free; in the script Dobby gasps at finding a sock inside the diary while Lucius calls him to heel.
- Referencia, parte del libro: Dobby, holding the sock Lucius threw, says in disbelief that master threw it, Dobby caught it and Dobby is free.
- Referencia, parte del guion: Harry gives Lucius Malfoy the diary and whispers to Dobby to open it; Dobby finds a sock inside and gasps, while Lucius shouts for him to come.

**Respuesta del sistema:** In the book, Harry frees Dobby by giving him a sock, which Dobby catches when Lucius Malfoy throws it away. [hp2:book:ch18:c017] In the script, Harry also frees Dobby with a sock, but the interaction is more detailed, showing Harry thrusting the diary into Malfoy's hand, which contains the sock inside. [hp2:script:sc135A:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch18:c017` [HP2 - BOOK - Chapter 18: Dobby’s Reward] He caught up with them at the top of the stairs. “Mr. Malfoy,” he gasped, skidding to a halt, “I’ve got something for you —” And he forced the smelly sock into Lucius Malfoy’s hand. “What the — ?” Mr. Malfoy ripped the sock off the diary, threw it aside, then looked furiously from the ruined book to Harry. “You’ll meet the same sticky end as your parents one of these days, Harry Potter,” he said softly. “They were meddlesome fools, too.” He turned to go. “Come, Dobby. I said, come.” But Dobby didn’t move. He was holding up Harry’s disgusting, slimy sock, and looking at it as though it were a priceless treasure. “Master has given a sock,” said the elf in wonderment. “Master gave it to Dobby.” “What’s that?” spat Mr. Malfoy. “What did you say?” “Got a sock,” said Dobby in disbelief. “Master threw it, and Dobby caught it, and Dobby — Dobby is free.” Lucius Malfoy stood frozen, staring at the elf. Then he lunged at Harry. “You’ve lost me my servant, boy!” But Dobby shouted, “You shall not harm Harry Potter!”
> `hp2:script:sc135A:c001` [HP2 - SCRIPT] EXT. DUMBLEDORE'S OFFICE - DAY (MOMENTS LATER) As the elevator opens, Harry dashes out. HARRY: Mr. Malfoy! I have something of yours. Harry comes up running, thrusts the diary into Malfoy's hand. LUCIUS MALFOY: Mine? I don't know what you're talking about. HARRY: I think you do, sir. I think you slipped it into Ginny Weasley's cauldron that day in Diagon Alley. Malfoy shoves the diary into Dobby's face, then leans close to Harry and, with a nasty grin, WHISPERS: LUCIUS MALFOY: Prove it! He turns away. As Dobby looks sadly back, clutching the diary in his hand, Harry mouths the words: Open it. Dobby looks down curiously. Inside... is a SOCK. He GASPS. LUCIOUS MALFOY: Dobby, come! Dobby! DOBBY: (in wonderment) Master has given Dobby a sock. Master has presented Dobby with clothes. Dobby is... free! LUCIUS MALFOY: What? I didn't -- He wheels, sees Harry standing with one leg crossed: His right ankle is bare. Instantly, Malfoy charges forth. LUCIUS MALFOY: You've lost me my servant! DOBBY: You shall not harm Harry Potter! Dobby steps between and -- BANG! Malfoy flies backwards, lands in a crumpled heap. Rising, he stares murderously at Harry. LUCIUS MALFOY: Mark my words, Harry Potter. You'll meet the same sticky end as your parents one of these days. They were meddlesome fools too. With that, he turns, storms off. DOBBY: Harry Potter freed Dobby! How can Dobby ever repay him? HARRY: Just promise me something. DOBBY: Anything, sir. HARRY: Never try to save my life again. Dobby grins then and -- CRACK! -- is gone.

---

## 33. d030 · factual-guion

**Pregunta:** In the film, how does Harry kill the basilisk, and what happens to his arm?

**Referencia:** He climbs the statue of Slytherin, takes the sword from the Sorting Hat and drives it up into the roof of the serpent's mouth; as it thrashes it drives a fang into Harry's arm, whose skin turns gray from the venom.

**Respuesta del sistema:** In the film, Harry kills the basilisk by driving the sword upward into the roof of the serpent's mouth. His arm is then pierced by a fang of the basilisk, causing him severe pain and poisoning. [hp2:script:sc133B:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:script:sc133B:c001` [HP2 - SCRIPT] INT. CHAMBER OF SECRETS - NIGHT Harry DASHES back into the main chamber. Ginny looks frighteningly pale. Riddle GRINS cruelly, almost SOLID now. TOM RIDDLE: Yes, Potter. The process is nearly complete. In a few minutes, Ginny Weasley will be dead. And I will cease to be a memory. Lord Voldemort will return. Very much... alive. Harry moves toward Ginny, then suddenly... the BASILISK SHOOTS OUT of the TUNNEL, HISSING directly in front of Harry. Trapped, Harry glances around, then -- impulsively -- LEAPS upward, begins to scale the statue of Salazar Slytherin. The serpent strikes madly, but Harry continues on, CLIMBING BOLDLY until he reaches the top. He turns. Sees the Sorting Hat. Sees what glitters within: the RUBY HANDLE of a SWORD. Harry WHEELS, sword in hand, and fends off the slashing serpent like St. George and the dragon. In a mad rush of courage, he PITCHES HIMSELF onto the serpent, SLIDES DOWN its back and rolls up, SWORD RAISED. Too tired to flee, Harry simply waits. The serpent rises and, FANGS BARED... STRIKES. Marshalling every ounce of strength left to him, Harry drives the sword upward, deep into the roof of the SERPENT'S mouth. It HISSES in PAIN, thrashing MADLY as it drives a FANG into Harry's arm. Harry clutches his arm in agony, stumbles back and falls to the floor, watching as the serpent THRASHES briefly... then goes STILL.

---

## 34. d128 · comparativa

**Pregunta:** How do Harry and Ron escape from Aragog's spiders in the book compared to the film script?

**Referencia:** In both they are saved by Mr. Weasley's wild Ford Anglia. In the book the car charges into the hollow with its horn blaring, knocking spiders over, and then drives itself out of the forest with Harry, Ron and Fang inside. In the script Ron drives, Harry blasts a spider off Ron with a spell, a stampede of spiders chases them, and when a giant tarantula blocks the only way out they force the jammed flying gear and the car takes off over the trees.
- Referencia, parte del libro: As the spiders close in, Mr. Weasley's car thunders down the slope with headlights glaring and horn screeching, knocking spiders aside; Harry and Ron jump in, Ron throws Fang in the back, and the car drives itself out through the forest without Ron touching the accelerator.
- Referencia, parte del guion: They escape in the car with Ron at the wheel; Harry hits a spider pulling Ron out with a blast of white light, a sea of spiders chases them, and a giant tarantula drops in front of the only escape route; the flying gear is jammed until Harry helps Ron push it and the car flies off over the trees.

**Respuesta del sistema:** In the book, Harry and Ron escape when Mr. Weasley's car arrives and drives them out of the hollow. [hp2:book:ch15:c024] In the film script, Harry and Ron also escape with the help of Mr. Weasley's car, but the car initially gets stuck and they have to manually roll up the windows to avoid the spiders. [hp2:script:sc121A:c005]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch15:c024` [HP2 - BOOK - Chapter 15: Aragog] Harry went back into Hagrid’s cabin to get the Invisibility Cloak. Fang was trembling under a blanket in his basket. When Harry got outside again, he found Ron being violently sick in the pumpkin patch. “Follow the spiders,” said Ron weakly, wiping his mouth on his sleeve. “I’ll never forgive Hagrid. We’re lucky to be alive.” “I bet he thought Aragog wouldn’t hurt friends of his,” said Harry. “That’s exactly Hagrid’s problem!” said Ron, thumping the wall of the cabin. “He always thinks monsters aren’t as bad as they’re made out, and look where it’s got him! A cell in Azkaban!” He was shivering uncontrollably now. “What was the point of sending us in there? What have we found out, I’d like to know?” “That Hagrid never opened the Chamber of Secrets,” said Harry, throwing the cloak over Ron and prodding him in the arm to make him walk. “He was innocent.” Ron gave a loud snort. Evidently, hatching Aragog in a cupboard wasn’t his idea of being innocent. As the castle loomed nearer Harry twitched the cloak to make sure their feet were hidden, then pushed the creaking front doors ajar. They walked carefully back across the entrance hall and up the marble staircase, holding their breath as they passed corridors where watchful sentries were walking. At last they reached the safety of the Gryffindor common room, where the fire had burned itself into glowing ash. They took off the cloak and climbed the winding stair to their dormitory.
> `hp2:script:sc121A:c005` [HP2 - SCRIPT] EXT. SPIDERS' HOLLOW - NIGHT Desperately, Harry swings the LANTERN in his hand. The spiders falter, then CREEP FORWARD again as the ARC of the LIGHT chases itself away. Around and around. Then: The LANTERN goes out. Harry pitches it aside. As one, he and Ron draw their wands. RON: Nice knowing you. They're done for. Fang WHIMPERS. The spiders draw closer, CLICKING FEVERISHLY, when... ... a LONG, LOUD HORN BLEATS. Seconds later, a BLAZE of LIGHT ignites the hollow and the FORD ANGLIA comes THUNDERING over the rim and down the slope, KNOCKING SPIDERS OUT OF ITS PATH. As it SCREECHES to a halt, the DOORS FLING OPEN. HARRY: Let's go! Harry, Ron and Fang LEAP INSIDE. Ron SHIFTS FRANTICALLY. A SPIDER appears at Harry's open window. HARRY: THE WINDOWS! ROLL UP THE WINDOWS! RON: (trying) I CAN'T! IT'S STUCK! Just then, a hairy leg reaches through Ron's window. Instantly, Ron HITS the gas, throws the car into REVERSE. Spiders scatter, but the TWO clinging to the side windows hold tight. As the CAR ZOOMS BACKWARDS out of the hollow, Harry rolls his window tight, SNAPPING OFF his SPIDER'S LEGS.

---

## 35. d102 · perturbada

**Pregunta:** why did harry finally feel calm at the feast after the dementor thing on the train

**Referencia:** Because he watched Dumbledore beaming around at the students; you couldn't help trusting Albus Dumbledore, and Harry felt really calm for the first time since the dementor had entered the compartment.

**Respuesta del sistema:** Harry felt calm at the feast after the dementor incident because Dumbledore's presence and demeanor were reassuring. As Harry watched Dumbledore beaming around at the students, he felt calm for the first time since the dementor had entered the train compartment. [hp3:book:ch05:c034]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:book:ch05:c034` [HP3 - BOOK - Chapter 5: The Dementor] He was often described as the greatest wizard of the age, but that wasn’t why Harry respected him. You couldn’t help trusting Albus Dumbledore, and as Harry watched him beaming around at the students, he felt really calm for the first time since the dementor had entered the train compartment. “Welcome!” said Dumbledore, the candlelight shimmering on his beard. “Welcome to another year at Hogwarts! I have a few things to say to you all, and as one of them is very serious, I think it best to get it out of the way before you become befuddled by our excellent feast. …” Dumbledore cleared his throat and continued, “As you will all be aware after their search of the Hogwarts Express, our school is presently playing host to some of the dementors of Azkaban, who are here on Ministry of Magic business.” He paused, and Harry remembered what Mr. Weasley had said about Dumbledore not being happy with the dementors guarding the school. “They are stationed at every entrance to the grounds,” Dumbledore continued, “and while they are with us, I must make it plain that nobody is to leave school without permission. Dementors are not to be fooled by tricks or disguises — or even Invisibility Cloaks,” he added blandly, and Harry and Ron glanced at each other. “It is not in the nature of a dementor to understand pleading or excuses. I therefore warn each and every one of you to give them no reason to harm you. I look to the prefects, and our new Head Boy and Girl, to make sure that no student runs afoul of the dementors,” he said.

---

## 36. d095 · referencia

**Pregunta:** In Chapter Ten of Harry Potter and the Philosopher's Stone, who bursts into the Halloween feast and what warning does he give?

**Referencia:** Professor Quirrell comes sprinting into the hall, terrified and with his turban askew, and tells Dumbledore that there is a troll in the dungeons.

**Respuesta del sistema:** Professor Quirrell bursts into the Halloween feast and warns everyone about a troll in the dungeons [hp1:book:ch10:c015].

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp1:book:ch10:c015` [HP1 - BOOK - Chapter 10: Halloween] A thousand live bats fluttered from the walls and ceiling while a thousand more swooped over the tables in low black clouds, making the candles in the pumpkins stutter. The feast appeared suddenly on the golden plates, as it had at the start-of-term banquet. Harry was just helping himself to a baked potato when Professor Quirrell came sprinting into the hall, his turban askew and terror on his face. Everyone stared as he reached Professor Dumbledore’s chair, slumped against the table, and gasped, “Troll — in the dungeons — thought you ought to know.” He then sank to the floor in a dead faint. There was an uproar. It took several purple firecrackers exploding from the end of Professor Dumbledore’s wand to bring silence. “Prefects,” he rumbled, “lead your Houses back to the dormitories immediately!” Percy was in his element. “Follow me! Stick together, first years! No need to fear the troll if you follow my orders! Stay close behind me, now. Make way, first years coming through! Excuse me, I’m a prefect!” “How could a troll get in?” Harry asked as they climbed the stairs. “Don’t ask me, they’re supposed to be really stupid,” said Ron. “Maybe Peeves let it in for a Halloween joke.” They passed different groups of people hurrying in different directions. As they jostled their way through a crowd of confused Hufflepuffs, Harry suddenly grabbed Ron’s arm.

---

## 37. d061 · comparativa

**Pregunta:** How does the aerial rescue of the wrongly accused man play out in the novel compared with the screenplay?

**Referencia:** In both Harry and Hermione use Buckbeak to rescue Sirius from the castle tower. In the book Harry realizes they have to fly Buckbeak to the window of Flitwick's office where Sirius is locked up; in the script Buckbeak carries Harry, Hermione and Sirius off the terrace and later sets them down in a courtyard where Sirius thanks them.
- Referencia, parte del libro: Harry realizes that Sirius is locked in Flitwick's office window and says they must fly Buckbeak up to the window so Sirius can escape on Buckbeak.
- Referencia, parte del guion: Buckbeak lifts Harry, Hermione and Sirius off the terrace just as Snape and Fudge reach the tower; Sirius later swings Hermione down in a courtyard and thanks them, telling Harry he'll be with him one day.

**Respuesta del sistema:** In the book, Harry and the Weasley brothers manage to pull Harry away from Uncle Vernon's grasp and get him into the car, where Fred tells them to put their foot down and they speed away. [hp2:book:ch03:c005]

In the script, the rescue scene is more detailed and dramatic. Harry is pulled back into the house by Uncle Vernon, and Ron grabs Harry's hand as Hedwig's cage opens and Hedwig pecks Uncle Vernon's hand. Ron and George then pull Harry into the air, and Fred tells them to put their foot down, causing the car to speed away. [hp2:script:sc017:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch03:c005` [HP2 - BOOK - Chapter 3: The Burrow] Harry and George threw their shoulders against the trunk and it slid out of the window into the back seat of the car. “Okay, let’s go,” George whispered. But as Harry climbed onto the windowsill there came a sudden loud screech from behind him, followed immediately by the thunder of Uncle Vernon’s voice. “THAT RUDDY OWL!” “I’ve forgotten Hedwig!” Harry tore back across the room as the landing light clicked on — he snatched up Hedwig’s cage, dashed to the window, and passed it out to Ron. He was scrambling back onto the chest of drawers when Uncle Vernon hammered on the unlocked door — and it crashed open. For a split second, Uncle Vernon stood framed in the doorway; then he let out a bellow like an angry bull and dived at Harry, grabbing him by the ankle. Ron, Fred, and George seized Harry’s arms and pulled as hard as they could. “Petunia!” roared Uncle Vernon. “He’s getting away! HE’S GETTING AWAY!” But the Weasleys gave a gigantic tug and Harry’s leg slid out of Uncle Vernon’s grasp — Harry was in the car — he’d slammed the door shut — “Put your foot down, Fred!” yelled Ron, and the car shot suddenly toward the moon. Harry couldn’t believe it — he was free. He rolled down the window, the night air whipping his hair, and looked back at the shrinking rooftops of Privet Drive. Uncle Vernon, Aunt Petunia, and Dudley were all hanging, dumbstruck, out of Harry’s window.
> `hp2:script:sc017:c001` [HP2 - SCRIPT] INT./EXT. HARRY'S BEDROOM/THE CAR - MOMENTS LATER Harry pushes the trunk over the sill into the Anglia's boot, then scrambles through the window himself, when... SQUAWK! HARRY: Hedwig! Harry clambers back, grabs Hedwig's cage, swings it onto the ledge, when... BAM! The bedroom door CRASHES OPEN. UNCLE VERNON: Petunia! He's getting away! As Harry leaps for the windowsill, Uncle Vernon CHARGES FORWARD and SNATCHES his ankle. Harry tumbles into the darkness, one hand gripping Hedwig's cage, the other reaching out and... CATCHING Ron's at the last possible second. Uncle Vernon puts both hands to Harry's ankle, pulls harder. Ron braces himself, pulls back. Harry hangs, stretched high over the lawn, directly above the mangled steel bars. CLOSEUP: Harry's hand begins to slip from Ron's fingers. INSIDE OF CAGE: Hedwig PECKS feverishly at the LOCK. CLOSE-UP: Ron. PANICKED. RON: Hold on, Harry! UNCLE VERNON: Oh no, boy! You and that bloody pigeon aren't going anywhere! CLOSE-UP: Harry's hand begins to slip away from Ron's. INSIDE OF CAGE: Hedwig PECKS HARDER and... the CAGE OPENS. Hedwig SWOOPS into the sky, WHEELS BACK and hammers her beak into Uncle Vernon's hand. He ROARS, stumbles back and... Ron and George pull Harry into the air. RON: Put your foot down, Fred! Like a rocket, the Anglia sails into the stars. Harry glances back, sees Aunt Petunia and Dudley join Uncle Vernon at the window. As Hedwig races up, soaring just beyond the car window, Ron turns to Harry. RON: By the way, Harry. Happy Birthday. DISSOLVE TO:

---

## 38. d012 · factual-libro

**Pregunta:** In the second book, what does Professor Binns tell the class when Hermione asks him about the Chamber of Secrets?

**Referencia:** He tells the legend that Slytherin built a hidden chamber that only his true heir could open to unleash a horror and purge unworthy students, then dismisses it as nonsense: the school has been searched many times and the chamber does not exist.

**Respuesta del sistema:** Professor Binns tells the class that the Chamber of Secrets is a legend about Slytherin building a hidden chamber in the castle, which he sealed until his true heir could open it and unleash a monster to purge the school of those unworthy to study magic. He also states that there is no evidence the Chamber exists and dismisses it as a myth. [hp2:book:ch09:c016] [hp2:book:ch09:c017]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch09:c016` [HP2 - BOOK - Chapter 9: The Writing on the Wall] “Reliable historical sources tell us this much,” he said. “But these honest facts have been obscured by the fanciful legend of the Chamber of Secrets. The story goes that Slytherin had built a hidden chamber in the castle, of which the other founders knew nothing. “Slytherin, according to the legend, sealed the Chamber of Secrets so that none would be able to open it until his own true heir arrived at the school. The heir alone would be able to unseal the Chamber of Secrets, unleash the horror within, and use it to purge the school of all who were unworthy to study magic.” There was silence as he finished telling the story, but it wasn’t the usual, sleepy silence that filled Professor Binns’s classes. There was unease in the air as everyone continued to watch him, hoping for more. Professor Binns looked faintly annoyed. “The whole thing is arrant nonsense, of course,” he said. “Naturally, the school has been searched for evidence of such a chamber, many times, by the most learned witches and wizards. It does not exist. A tale told to frighten the gullible.” Hermione’s hand was back in the air. “Sir — what exactly do you mean by the ‘horror within’ the Chamber?” “That is believed to be some sort of monster, which the Heir of Slytherin alone can control,” said Professor Binns in his dry, reedy voice.
> `hp2:book:ch09:c017` [HP2 - BOOK - Chapter 9: The Writing on the Wall] “Sir — what exactly do you mean by the ‘horror within’ the Chamber?” “That is believed to be some sort of monster, which the Heir of Slytherin alone can control,” said Professor Binns in his dry, reedy voice. The class exchanged nervous looks. “I tell you, the thing does not exist,” said Professor Binns, shuffling his notes. “There is no Chamber and no monster.” “But, sir,” said Seamus Finnigan, “if the Chamber can only be opened by Slytherin’s true heir, no one else would be able to find it, would they?” “Nonsense, O’Flaherty,” said Professor Binns in an aggravated tone. “If a long succession of Hogwarts headmasters and headmistresses haven’t found the thing —” “But, Professor,” piped up Parvati Patil, “you’d probably have to use Dark Magic to open it —” “Just because a wizard doesn’t use Dark Magic doesn’t mean he can’t, Miss Pennyfeather,” snapped Professor Binns. “I repeat, if the likes of Dumbledore —” “But maybe you’ve got to be related to Slytherin, so Dumbledore couldn’t —” began Dean Thomas, but Professor Binns had had enough. “That will do,” he said sharply. “It is a myth! It does not exist! There is not a shred of evidence that Slytherin ever built so much as a secret broom cupboard! I regret telling you such a foolish story! We will return, if you please, to history, to solid, believable, verifiable fact!”

---

## 39. d109 · factual-libro

**Pregunta:** In the second book, what did Ernie Macmillan tell Harry in Herbology after Hermione had been attacked, and who did he then suggest might be Slytherin's heir?

**Referencia:** He formally apologized for ever suspecting Harry, saying he knew Harry would never attack Hermione and that they were all in the same boat now; then he suggested Draco Malfoy might be Slytherin's heir.

**Respuesta del sistema:** In Herbology, Ernie Macmillan told Harry that he thought Harry was the one who attacked Hermione and that Draco Malfoy seemed very pleased about the attacks, suggesting he might be Slytherin's heir. [hp2:book:ch15:c005]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp2:book:ch15:c005` [HP2 - BOOK - Chapter 15: Aragog] “Hurry up, I’ve got to take you all to Herbology,” barked Snape over the class’s heads, and off they marched, with Harry, Ron, and Dean bringing up the rear, Ron still trying to get loose. It was only safe to let go of him when Snape had seen them out of the castle and they were making their way across the vegetable patch toward the greenhouses. The Herbology class was very subdued; there were now two missing from their number, Justin and Hermione. Professor Sprout set them all to work pruning the Abyssinian Shrivelfigs. Harry went to tip an armful of withered stalks onto the compost heap and found himself face-to-face with Ernie Macmillan. Ernie took a deep breath and said, very formally, “I just want to say, Harry, that I’m sorry I ever suspected you. I know you’d never attack Hermione Granger, and I apologize for all the stuff I said. We’re all in the same boat now, and, well —” He held out a pudgy hand, and Harry shook it. Ernie and his friend Hannah came to work at the same Shrivelfig as Harry and Ron. “That Draco Malfoy character,” said Ernie, breaking off dead twigs, “he seems very pleased about all this, doesn’t he? D’you know, I think he might be Slytherin’s heir.”

---

## 40. d098 · referencia

**Pregunta:** In scene 61 of the third film, while the pupils spend the night on the floor of the hall, what does Snape insinuate to the headmaster and how does Dumbledore reply?

**Referencia:** Snape hints that Black could not have entered the castle undetected on his own, recalling his concerns about a professor Dumbledore appointed. Dumbledore answers that he does not believe any professor in the castle would have helped Sirius Black get in, that the castle is safe, and that the students can return to their Houses tomorrow.

**Respuesta del sistema:** Snape insinuates that Dumbledore's choice of professors might have compromised the castle's security by saying, "You may recall, prior to the start of term, I did express my concerns when you appointed Professor --" [hp3:script:sc061:c001]. Dumbledore replies, "I do not believe a single professor inside this castle would have helped Sirius Black enter it, Severus." [hp3:script:sc061:c001]

**Pasajes citados (contra estos se juzga la fidelidad):**

> `hp3:script:sc061:c001` [HP3 - SCRIPT] INT. GREAT HALL - NIGHT (HOURS LATER) CAMERA DRIFTS THROUGH the silent room, OVER an ocean of SLEEPING BAGS, FINDS Harry lying awake, staring at the net of stars glimmering beyond the highest window. A gentle CREAK is heard and Harry's eyes shift, see Snape pass through the great doors, converge with Dumbledore. SNAPE: I've done the dungeons, Headmaster. No sign of Black. Nor anywhere else in the castle. DUMBLEDORE: (nodding) I didn't really expect him to linger. SNAPE: Remarkable feat, don't you think? To enter Hogwarts castle on one's own, completely undetected... Dumbledore gazes at the students, refusing to take the bait. SNAPE: You may recall, prior to the start of term, I did express my concerns when you appointed Professor -- DUMBLEDORE: I do not believe a single professor inside this castle would have helped Sirius Black enter it, Severus. As Snape's eyes glitter darkly, Dumbledore gazes out over the slumbering students. DUMBLEDORE: No... I feel quite confident the castle is safe. And I'm more than willing to let the students return to their Houses. But tomorrow. For now, let them sleep... As Dumbledore's gaze finds Harry, he shuts his eyes, feigns sleep. DUMBLEDORE: It's astonishing what the body can endure when the mind allows itself to rest.

---
