// 대사 나누기 (감정 탐색 말풍선·동화 말풍선 공통): 문장, 의미 단위 줄, 장.
export function sentencesOf(text) {
  const out = []
  for (const part of (text || '').split(/\n\n|(?<=[.!?])\s+/).map((t) => t.trim()).filter(Boolean)) {
    if (out.length && out[out.length - 1].length <= 3) out[out.length - 1] += ' ' + part
    else out.push(part)
  }
  return out
}
// 한 문장 안에서 의미 단위로 줄 바꾸기: '~고', '~서', '~면', '~니까', '~때', 쉼표 뒤에서, 앞뒤가 너무 짧지 않을 때만.
// 예: '딸기 케이크를 먹고 / 입꼬리가 쏙 올라가고, / 눈도 반달처럼 웃었지!'
const PHRASE_END = /(,|고|[^에]서|면|거나|니까|때|때는|때도|는데|지만)$/
export function phrasesOf(sentence) {
  const words = sentence.split(' ')
  const out = []
  let line = []
  words.forEach((word, index) => {
    line.push(word)
    const rest = words.slice(index + 1).join(' ')
    if (PHRASE_END.test(word) && line.join(' ').length >= 6 && rest.length >= 6) {
      out.push(line.join(' '))
      line = []
    }
  })
  if (line.length) out.push(line.join(' '))
  return out
}
// 대사 장 나누기: 한 장에 의미 단위 줄이 4줄까지 (예: '방금 내 얼굴 봤어? / 딸기 케이크를 먹고 / 입꼬리가 쏙
// 올라가고, / 눈도 반달처럼 웃었지!'가 1장, 다음 문장은 2장). 각 장이 시작하는 문장 번호.
export function pagesOf(sentences, most = 4) {
  const starts = []
  let lines = most
  sentences.forEach((sentence, index) => {
    const count = phrasesOf(sentence).length
    if (lines + count > most) {
      starts.push(index)
      lines = 0
    }
    lines += count
  })
  return starts
}
