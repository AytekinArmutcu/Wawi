import DOMPurify from 'dompurify';

// Mail-HTML, das **inline im App-DOM** angezeigt wird (AUDIT.md #72).
//
// DOMPurify entfernt in der Standardeinstellung Skripte und Ereignis-
// Attribute, laesst aber <style>, <form>, Eingabefelder und frei
// positionierte Elemente stehen. Ein <div style="position:fixed"> aus einem
// Produktnamen haette damit den ganzen Versand-Dialog ueberlagern und eine
// Anmeldemaske vortaeuschen koennen. Der Server escaped die Stammdaten
// inzwischen selbst; das hier ist die zweite Linie.
//
// Inline-`style` bleibt erlaubt - die Mails sind damit gestaltet -, nur
// Positionierung und Ebenen nicht. Die Vorschau in einem `<iframe sandbox>`
// (`shared/EmailPreviewPanel`) braucht das nicht: dort bleibt alles im Rahmen.
const VERBOTENE_TAGS = ['style', 'form', 'input', 'button', 'textarea', 'select',
  'option', 'iframe', 'object', 'embed', 'svg', 'math', 'link', 'meta', 'base'];
// Nur ganze Eigenschaften am Deklarationsanfang - `border-left` und
// `margin-top` stehen in fast jeder Mail und sind harmlos.
const VERBOTENE_STILE = /(^|;)\s*(position|z-index|inset|top|left|right|bottom)\s*:|url\s*\(|expression\s*\(/i;

function stilPruefen(_node, data) {
  if (data.attrName === 'style' && VERBOTENE_STILE.test(data.attrValue || '')) {
    data.keepAttr = false;
  }
}

export function sanitizeMailPreview(html) {
  DOMPurify.addHook('uponSanitizeAttribute', stilPruefen);
  try {
    return DOMPurify.sanitize(html || '', { FORBID_TAGS: VERBOTENE_TAGS });
  } finally {
    DOMPurify.removeHook('uponSanitizeAttribute');
  }
}
