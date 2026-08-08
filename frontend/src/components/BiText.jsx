/**
 * Text that may switch between Arabic and English line by line.
 *
 * Direction is set per line, not per block. Bilingual ads are the norm in
 * these markets, and applying one direction to a whole paragraph drags the
 * English lines to the right-hand side along with the Arabic ones. Each line
 * gets dir="auto" so the browser reads its first strong character and
 * decides for that line alone.
 *
 * Nothing here sets text-align, so alignment follows direction the way the
 * browser intends.
 */
export default function BiText({ text, className = "", lineClassName = "", as: Tag = "div" }) {
  const value = String(text ?? "");
  if (!value.trim()) return null;

  return (
    <Tag className={className}>
      {value.split(/\r?\n/).map((line, index) =>
        line.trim() === "" ? (
          <span key={index} className="block h-2" aria-hidden="true" />
        ) : (
          <span key={index} dir="auto" className={`block ${lineClassName}`}>
            {line}
          </span>
        ),
      )}
    </Tag>
  );
}
