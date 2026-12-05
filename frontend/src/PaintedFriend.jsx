import React, { useContext, useId } from 'react'
import { FriendCharm } from './FriendLook.jsx'
import { NarrationActive } from './narration.js'

// Coordinates are in pixels of the three original, transparent cover illustrations.
const faces = {
  rabbit: {
    width: 445,
    height: 724,
    eyes: [
      [171, 307],
      [306, 302],
    ],
    eyeR: [16, 19],
    mouth: [241, 346],
    muzzleSample: 40,
    ink: '#794720',
    paw: 'M-5 330H56L62 349Q92 347 109 393Q120 416 144 430L160 475 155 502 119 519H-5Z',
    wrist: [142, 479],
    neck: 420,
  },
  lion: {
    width: 590,
    height: 724,
    eyes: [
      [230, 291],
      [373, 284],
    ],
    eyeR: [18, 20],
    mouth: [305, 335],
    muzzleSample: 38,
    ink: '#874d1f',
    paw: 'M35 349L72 348Q88 321 109 343Q130 325 155 349Q166 357 176 380L205 412 243 488 184 517 52 446Z',
    wrist: [207, 478],
    neck: 430,
    browMarks: [
      [224, 235],
      [376, 230],
    ],
  },
  bear: {
    width: 500,
    height: 667,
    eyes: [
      [191, 224],
      [347, 222],
    ],
    eyeR: [19, 21],
    mouth: [272, 273],
    muzzleSample: 35,
    ink: '#683c20',
    paw: 'M-5 254L61 274Q92 267 114 300Q130 338 158 356L173 413 141 444 80 428-5 384Z',
    wrist: [145, 410],
    neck: 348,
  },
}

// Keep animation coordinates local to the feature. Its clipped window stays attached to the face.
function FacePatch({ imageId, x, y, width, height, scale = 1, className }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <svg
        x={-width / 2}
        y={-height / 2}
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        overflow="hidden"
      >
        <g className={className + ' edu-painted-patch'}>
          <svg
            width={width}
            height={height}
            viewBox={`${x - width / 2} ${y - height / 2} ${width} ${height}`}
            overflow="hidden"
          >
            <use href={'#' + imageId} />
          </svg>
        </g>
      </svg>
    </g>
  )
}

function Eyes({ face, feeling, imageId, softEdge, smileEyes }) {
  const [rx, ry] = face.eyeR
  const id = useId()
  return (
    <>
      {face.eyes.map(([x, y], index) => {
        const maskId = id + '-eye-' + index
        // The clear fur between the eyes and above the nose has no lash or eyebrow marks.
        return (
          <React.Fragment key={index}>
            <mask
              id={maskId}
              maskUnits="userSpaceOnUse"
              x={x - rx - 8}
              y={y - ry - 8}
              width={2 * rx + 16}
              height={2 * ry + 16}
            >
              <ellipse cx={x} cy={y} rx={rx + 8} ry={ry + 8} fill={softEdge} />
            </mask>
            <g mask={'url(#' + maskId + ')'}>
              <use href={'#' + imageId} x={(index === 0 ? -1 : 1) * (2 * rx + 6)} y={ry + 4} />
            </g>
            {smileEyes ? (
              <path d={`M ${x - rx} ${y + 2} q ${rx} ${-ry} ${2 * rx} 0`}
                fill="none" stroke={face.ink} strokeWidth="5" strokeLinecap="round" />
            ) : <FacePatch
              imageId={imageId}
              x={x}
              y={y}
              width={2 * rx + 6}
              height={2 * ry + 6}
              scale={feeling === 'surprise' ? 1.16 : feeling === 'fear' ? 1.1 : feeling === 'disgust' ? 0.9 : 1}
              className="edu-character-eyes"
            />}
          </React.Fragment>
        )
      })}
    </>
  )
}

function Brows({ face, feeling, imageId, softEdge }) {
  const id = useId()
  if (feeling === 'joy' || feeling === 'neutral') return null
  return (
    <>
      {face.browMarks?.map(([x, y], index) => (
        <React.Fragment key={index}>
          <mask
            id={id + index}
            maskUnits="userSpaceOnUse"
            x={x - 20}
            y={y - 12}
            width="40"
            height="24"
          >
            <ellipse cx={x} cy={y} rx="20" ry="12" fill={softEdge} />
          </mask>
          <g mask={'url(#' + id + index + ')'}>
            <use href={'#' + imageId} y="-18" />
          </g>
        </React.Fragment>
      ))}
      {face.eyes.map(([x, y], index) => (
        <g key={index} transform={`translate(${x} ${y - face.eyeR[1] - 10})`}>
          <g transform={index === 1 ? 'scale(-1 1)' : undefined}>
            <path
              className={feeling === 'anger' || feeling === 'disgust' ? 'edu-character-brow' : undefined}
              d={
                feeling === 'anger'
                  ? 'M-14 -7 Q-4 -2 13 5'
                  : feeling === 'sad'
                    ? 'M-14 3 Q1 2 12 -8'
                    : feeling === 'fear' // inner ends raised high, like sad but wider open
                      ? 'M-14 2 Q-1 -1 12 -12'
                      : feeling === 'disgust' // lowered and a little pinched toward the nose
                        ? 'M-14 -4 Q-3 -1 12 2'
                        : 'M-14 -4 Q-3 -13 11 -8'
              }
              fill="none"
              stroke={face.ink}
              strokeWidth="5"
              strokeOpacity=".91"
              strokeLinecap="round"
            />
          </g>
        </g>
      ))}
    </>
  )
}

// The talking mouth for each face (null: no talking mouth, the head moves instead).
const SPEAKING_MOUTH = {
  joy: (
    <>
      <path d="M-24 0 Q0 6 24 0 Q20 26 0 26 Q-18 26 -24 0Z" fill="#663a2c" />
      <path d="M-12 19 Q0 12 13 19 Q0 27 -12 19Z" fill="#bd7765" />
    </>
  ),
  // the resting sad arch (corners down), a little open under it
  sad: <path d="M-24 10 Q-4 -12 4 -8 Q14 -9 24 9 Q12 6 0 6 Q-12 6 -24 10Z" fill="#663a2c" />,
  surprise: (
    <>
      <ellipse cy="10" rx="12" ry="16" fill="#663a2c" />
      <path d="M-7 18q7-7 14-1-5 7-13 4Z" fill="#bd7765" />
    </>
  ),
  anger: <path d="M-22 0 Q-8 -3 0 -5 Q9 -3 22 -1 Q12 7 0 7 Q-12 7 -22 0Z" fill="#663a2c" />,
  neutral: <path d="M-18 0 Q0 -2 18 0 Q12 9 0 9 Q-12 9 -18 0Z" fill="#663a2c" />,
  fear: null,
  disgust: null,
}

function Mouth({ face, feeling, imageId, softEdge }) {
  const id = useId()
  const [x, y] = face.mouth
  return (
    <>
      <mask id={id} maskUnits="userSpaceOnUse" x={x - 60} y={y - 24} width="120" height="55">
        <ellipse cx={x} cy={y + 2} rx="59" ry="26" fill={softEdge} />
      </mask>
      <g mask={'url(#' + id + ')'}>
        <use href={'#' + imageId} y={-face.muzzleSample} />
      </g>
      <g className="resting-mouth">
        {feeling === 'joy' ? (
          <FacePatch
            imageId={imageId}
            x={x}
            y={y + 3}
            width={106}
            height={50}
            className="edu-character-mouth"
          />
        ) : (
          <g transform={`translate(${x} ${y})`}>
            <path
              d="M0 -16 Q1 -10 0 -7"
              fill="none"
              stroke={face.ink}
              strokeWidth="4"
              strokeLinecap="round"
            />
            {feeling === 'surprise' ? (
              <g className="edu-character-mouth">
                <ellipse cy="13" rx="12" ry="17" fill={face.ink} />
                <path d="M-7 21q7-7 14-1-5 7-13 4Z" fill="#c17859" />
              </g>
            ) : (
              <path
                className="edu-character-mouth"
                d={
                  feeling === 'sad'
                    ? 'M-29 13 Q-6 -9 3 -5 Q14 -7 29 11'
                    : feeling === 'neutral'
                      ? 'M-19 2 Q-8 4 0 -2 Q8 4 19 2'
                      : feeling === 'fear' // lips pulled to the sides, a small wave
                        ? 'M-27 5 Q-15 -1 -6 4 Q3 9 12 3 Q20 -1 27 5'
                        : feeling === 'disgust' // upper lip raised on one side
                          ? 'M-23 6 Q-12 -6 -1 -3 Q11 2 23 4'
                          : 'M-24 3 Q-9 0 0 -3 Q10 0 23 1'
                }
                fill="none"
                stroke={face.ink}
                strokeWidth="5"
                strokeLinecap="round"
              />
            )}
          </g>
        )}
      </g>
      {/* Talking keeps the face's own mouth shape: the open smile only for joy; sad a small drooping mouth,
          surprise its round mouth, anger and neutral a straight one, each opening a little. A face without one
          (fear, disgust) keeps its resting mouth and moves the head a little instead (CSS). */}
      {SPEAKING_MOUTH[feeling] !== null && (
        <g transform={`translate(${x} ${y + 3})`} className="speaking-mouth" data-mouth={SPEAKING_MOUTH[feeling] ? feeling : 'joy'}>
          <g>{SPEAKING_MOUTH[feeling] || SPEAKING_MOUTH.joy}</g>
        </g>
      )}
    </>
  )
}

function WavingPose({ imageId, face }) {
  const id = useId()
  return (
    <>
      <defs>
        <clipPath id={id + '-paw'}>
          <path d={face.paw} />
        </clipPath>
      </defs>
      <use href={'#' + imageId} />
      <g transform={`translate(${face.wrist[0]} ${face.wrist[1]})`}>
        <g className="edu-character-paw">
          <g
            transform={`translate(${-face.wrist[0]} ${-face.wrist[1]})`}
            clipPath={'url(#' + id + '-paw)'}
          >
            <use href={'#' + imageId} />
          </g>
        </g>
      </g>
    </>
  )
}

// The head bowed a little, the body as it stands (the sad face in lesson 3). The picture is split at the
// neck (face.neck: the top of the scarf, in picture pixels): above it, minus the raised paw (face.paw), is the
// head, pressed down towards the neck by BOW of its height with its face and hat, the way a head tipped forward
// looks from the front. The neck line itself does not move, so head and body still meet with no seam.
// A still picture, so it stays bowed with reduced motion too.
const BOW = 0.06

function BowedFriend({ imageId, face, features, kind, charm, headwear }) {
  const id = useId()
  const big = 4000
  return (
    <>
      <defs>
        <mask id={id + '-head'} maskUnits="userSpaceOnUse" x={-big} y={-big} width={2 * big} height={2 * big}>
          <rect x={-big} y={-big} width={2 * big} height={big + face.neck} fill="white" />
          <path d={face.paw} fill="black" />
        </mask>
        <mask id={id + '-body'} maskUnits="userSpaceOnUse" x={-big} y={-big} width={2 * big} height={2 * big}>
          <rect x={-big} y={face.neck} width={2 * big} height={big} fill="white" />
          <path d={face.paw} fill="white" />
        </mask>
      </defs>
      <g className="edu-character-bowed" transform={`translate(0 ${face.neck}) scale(1 ${1 - BOW}) translate(0 ${-face.neck})`}>
        <g mask={'url(#' + id + '-head)'}>
          <use href={'#' + imageId} />
        </g>
        {features}
        <FriendCharm kind={kind} charm={null} headwear={headwear} />
      </g>
      <g mask={'url(#' + id + '-body)'}>
        <use href={'#' + imageId} />
      </g>
      <FriendCharm kind={kind} charm={charm} headwear={null} />
    </>
  )
}

// The seven feelings (공통 감정 코드). fear and disgust drawings are drafts awaiting the team's review.
export const DRAWN_FEELINGS = new Set(['neutral', 'joy', 'sad', 'surprise', 'anger', 'fear', 'disgust'])

export function PaintedFriend({
  kind,
  src,
  label,
  feeling,
  gesture,
  actionKey,
  active,
  charm,
  headwear,
  cover = false,
  className = '',
  emote = null,
  emoteKey,
  emoteNow = false,
  bow = false,
  smileEyes = false,
}) {
  // Faces are drawn for these feelings only; a new emotion without a drawn face looks calm.
  if (!DRAWN_FEELINGS.has(feeling)) feeling = 'neutral'
  // emote: a one-time whole-body movement for a feeling (activities.css edu-emote-*), replayed only when
  // emoteKey changes. emoteNow: it plays in this scene, so the scene's gesture waits until it is done.
  if (!DRAWN_FEELINGS.has(emote) || emote === 'neutral') emote = null
  const id = useId()
  const face = faces[kind]
  const imageId = id + '-original'
  const softEdge = 'url(#' + id + '-soft)'
  const insetTop = 5
  const scale = 297 / face.height
  const insetLeft = 133 - (face.width * scale) / 2
  // bow: lower the head when the face is sad (lesson 3 only; other lessons keep the friend upright).
  const bowed = bow && feeling === 'sad' && face.neck !== undefined
  const features = (
    <>
      <Eyes {...{ face, feeling, imageId, softEdge, smileEyes }} />
      <Brows {...{ face, feeling, imageId, softEdge }} />
      <Mouth {...{ face, feeling, imageId, softEdge }} />
    </>
  )
  return (
    <svg
      className={('edu-portrait ' + className).trim()}
      viewBox={cover ? `0 0 ${face.width} ${face.height}` : "7 0 252 317"}
      preserveAspectRatio="xMidYMax meet"
      role="img"
      aria-labelledby={id}
      data-active={active}
      data-friend={kind}
    >
      <title id={id}>{label}</title>
      <defs>
        <image id={imageId} href={src} width={face.width} height={face.height} />
        <radialGradient id={id + '-soft'}>
          <stop offset=".78" stopColor="white" />
          <stop offset="1" stopColor="white" stopOpacity="0" />
        </radialGradient>
      </defs>
      {!cover && <ellipse cx="138" cy="300" rx="57" ry="6" fill="#454a28" opacity=".18" />}
      <g className="edu-character-body" key={emote ? emoteKey : 'still'} data-emote={emote || undefined}
        data-emote-now={(emote && emoteNow) || undefined}>
      <g transform={cover ? undefined : `translate(${insetLeft} ${insetTop}) scale(${scale})`}>
        <g key={actionKey} data-gesture={gesture} data-feeling={feeling}>
          <g className="edu-character-head" data-bowed={bowed || undefined}>
            {bowed ? (
              <BowedFriend {...{ imageId, face, features, kind, charm, headwear }} />
            ) : (
              <>
                {gesture === 'speak' ? (
                  <WavingPose imageId={imageId} face={face} />
                ) : (
                  <use href={'#' + imageId} />
                )}
                {features}
                <FriendCharm kind={kind} charm={charm} headwear={headwear} />
              </>
            )}
          </g>
        </g>
      </g>
      </g>
    </svg>
  )
}

export function GuidePortrait({ friend, className, active, smileEyes = false }) {
  const sceneActive = useContext(NarrationActive)
  return (
    <PaintedFriend cover kind={friend.id} src={friend.image} label={friend.name}
      feeling="joy" smileEyes={smileEyes} active={active ?? sceneActive} charm={friend.charm} headwear={friend.headwear}
      className={className} />
  )
}
