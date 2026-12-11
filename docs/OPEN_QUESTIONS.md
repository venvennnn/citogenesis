# Open questions

Facts that were not verified are listed here and left null in the graph. They are not filled with a plausible value.

## Alan MacMasters

`Alan MacMasters` with `redirects=1` resolves to the article **Alan MacMasters hoax** (page id 77068078). That page exists, so the title is not `UNCHECKABLE`. For the phrase "electric toaster" the first revision is 1226979091 at 2024-06-02T22:42:23Z and the verdict is `CLEAN`: fetched pages that contain the phrase are dated before that revision, including the BBC page (JSON-LD 2022-11-19) and the Hennepin History page (JSON-LD 2018-09-10). The deleted biography is not the page Wikipedia returns.

## Maurice Jarre

The fetched Guardian obituary quotes "final waltz playing in my head" and says the line was never said by the composer. It is curated as a debunk. Its JSON-LD `datePublished` is 2009-03-30T23:01:00Z, which is the obituary timestamp, not a separate correction date. After that debunk the verdict is `INCONCLUSIVE` (`unsourced_at_t0`, `source_date_unknown`). Press pages that repeated the quote were not fetched, so the case does not claim `ECHO_NO_LOOP`.

## Citation template `year=`

`wikitext.py` reads a citation template's `date=` field and does not read `year=`. A `{{cite journal}}` that has only `year=` contributes no publication date. That is why a 2007 journal citation on Coati stays undated.

## Telegraph wildlife URL

`http://www.telegraph.co.uk/earth/wildlife/7841796/Scorpions-Brazilian-aardvarks-and-wallabies-all-found-living-wild-in-UK-study-finds.html` is in the Coati graph with a Wayback upper bound of 2010-06-25 only. No HTML body for the live URL is in `data/cache/http/`.

## Cambridge University Press chapter

Wikipedia's Circular reporting article quotes a sentence about "Brazilian aardvarks" from a chapter in *The Legacy of Dutch Brazil* (Cambridge University Press, ISBN 978-1-107-06117-0, 2014). The quoted sentence was not checked against the book. The work is not in `cases/coati.yaml` until that page is read or a quotation with its own citation is in hand.

## Press URLs named on Circular reporting

The Circular reporting article names a 21 June 2010 Independent piece ("From wallabies to chipmunks…", Jonathan Brown), a Daily Express piece ("Exotic animals could wipe out native wildlife", John Ingham), and a Metro piece ("Scorpions, wallabies and aadvarks 'invading Britain'"). Their live URLs were not copied from memory. A case entry is added only after the URL is read from a page this tool fetched.

## Book page text

*The Book of Barely Imagined Beings* (University of Chicago Press, 2013, ISBN 978-0-226-04470-5) is cited by Wiktionary's Citations:Brazilian aardvark as quoting the nickname. The University of Chicago Press catalog lists the book. The page image of the book itself was not fetched, so the case records the book as a curated repeat with that citation, and `cited_back_on_wikipedia` stays null unless a cached Wikipedia revision contains the ISBN or URL.
