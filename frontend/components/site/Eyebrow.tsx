/** Надзаголовок раздела: номер курсивом антиквы, черта и подпись капителью. */
export function Eyebrow({ index, text, className = "" }: { index?: string; text: string; className?: string }) {
  return (
    <p className={`eyebrow flex items-center gap-3 ${className}`}>
      {index && (
        <>
          <span className="font-display text-[17px] font-medium normal-case italic tracking-normal">{index}</span>
          <span aria-hidden="true" className="h-px w-8 bg-current opacity-50" />
        </>
      )}
      {text}
    </p>
  );
}
