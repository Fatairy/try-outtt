interface Props {
  text: string;
  quote?: string;
}

export function HighlightedText({ text, quote }: Props) {
  if (!quote || !text.includes(quote)) return <>{text}</>;
  const start = text.indexOf(quote);
  const end = start + quote.length;
  return (
    <>
      {text.slice(0, start)}
      <mark>{text.slice(start, end)}</mark>
      {text.slice(end)}
    </>
  );
}
