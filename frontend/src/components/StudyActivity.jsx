import { useState } from "react";

export function Quiz({ questions }) {
  const [answers, setAnswers] = useState({});
  const [graded, setGraded] = useState(false);
  const score = questions.reduce((total, item, index) => total + (answers[index] === item.answer ? 1 : 0), 0);
  return <form className="study-activity" onSubmit={(event) => { event.preventDefault(); setGraded(true); }}>
    {questions.map((item, index) => (
      <fieldset key={index} disabled={graded}>
        <legend>{index + 1}. {item.question}</legend>
        {item.options.map((option, choice) => (
          <label key={choice}>
            <input type="radio" name={"question-" + index} checked={answers[index] === choice}
              onChange={() => setAnswers({ ...answers, [index]: choice })} /> {option}
          </label>
        ))}
        {graded && <p><strong>{item.options[item.answer]}</strong> {item.explanation}</p>}
      </fieldset>
    ))}
    {graded ? <>
      <p role="status">Score {score} of {questions.length}</p>
      <button type="button" onClick={() => { setAnswers({}); setGraded(false); }}>Retry quiz</button>
    </> : <button type="submit" disabled={Object.keys(answers).length !== questions.length}>Check answers</button>}
  </form>;
}

export function Flashcards({ cards, progress, onMark, busy }) {
  const [index, setIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const card = cards[index];
  const known = Object.values(progress).filter((status) => status === "known").length;
  const difficult = Object.values(progress).filter((status) => status === "difficult").length;
  function move(next) {
    setIndex(next);
    setRevealed(false);
  }
  return <section className="study-activity" aria-label="Flashcards">
    <p>Card {index + 1} of {cards.length} / {known} known / {difficult} difficult</p>
    <p><strong>{card.front}</strong></p>
    {revealed && <p>{card.back}</p>}
    <div className="timetable-actions">
      <button type="button" disabled={index === 0} onClick={() => move(index - 1)}>Previous card</button>
      <button type="button" aria-expanded={revealed} onClick={() => setRevealed(!revealed)}>{revealed ? "Hide answer" : "Reveal answer"}</button>
      <button type="button" disabled={index === cards.length - 1} onClick={() => move(index + 1)}>Next card</button>
    </div>
    <div className="timetable-actions">
      {["known", "difficult"].map((mark) => (
        <button type="button" key={mark} disabled={!revealed || busy} aria-pressed={progress[index] === mark}
          onClick={() => onMark(index, mark)}>{mark === "known" ? "Mark known" : "Mark difficult"}</button>
      ))}
    </div>
  </section>;
}
