// Belege, die der Server nicht lesen konnte, fehlen in einer Übersicht — sie
// sind aber **da** (AUDIT.md #33, #76). Der Server nennt Zahl und Nummern im
// Kopf der Antwort; hier wird daraus eine sichtbare Meldung. Eine Lücke, die
// niemand sieht, ist schlimmer als eine, die gemeldet wird.
export function meldeUnlesbare(res, toast, belegart) {
  const anzahl = Number(res?.headers?.['x-unreadable-count'] || 0);
  if (anzahl > 0) {
    toast({
      title: `${anzahl} ${belegart} nicht darstellbar`,
      description: `${res.headers['x-unreadable'] || ''} — angelegt, aber nicht lesbar. Bitte melden.`,
      variant: 'destructive',
    });
  }
}
