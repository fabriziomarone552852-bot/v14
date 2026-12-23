import React from 'react';

export const STAR_SVG_PATH =
  'M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z';

const STAR_INDICES = [0, 1, 2, 3, 4] as const;
const HALF_STAR_CLIP_STYLE = { clipPath: 'inset(0 50% 0 0)' } as const;

export interface ReadonlyStarRatingProps {
  value: number;
  hideNumber: boolean;
  finalIconClass: string;
  activeColorClass: string;
  gapClassName: string;
}

/**
 * Percorso statico leggero per stelle di sola lettura (Hall of Fame, Rewatch, liste voti):
 * zero hook di stato/ref, zero listener pointer/keyboard e zero `<linearGradient>` per riga.
 */
export const ReadonlyStarRating: React.FC<ReadonlyStarRatingProps> = ({
  value,
  hideNumber,
  finalIconClass,
  activeColorClass,
  gapClassName,
}) => (
  <div className="inline-flex items-center select-none">
    <div className={`flex items-center ${gapClassName}`}>
      {STAR_INDICES.map((index) => {
        const starValue = index + 1;
        if (value >= starValue) {
          return (
            <svg
              key={index}
              className={`${finalIconClass} shrink-0 pointer-events-none ${activeColorClass}`}
              fill="currentColor"
              viewBox="0 0 24 24"
            >
              <path d={STAR_SVG_PATH} />
            </svg>
          );
        }
        if (value >= starValue - 0.5) {
          return (
            <svg
              key={index}
              className={`${finalIconClass} shrink-0 pointer-events-none`}
              viewBox="0 0 24 24"
            >
              <path
                className="text-gray-300"
                fill="none"
                stroke="currentColor"
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.5}
                d={STAR_SVG_PATH}
              />
              <path
                className={activeColorClass}
                fill="currentColor"
                style={HALF_STAR_CLIP_STYLE}
                d={STAR_SVG_PATH}
              />
            </svg>
          );
        }
        return (
          <svg
            key={index}
            className={`${finalIconClass} shrink-0 pointer-events-none text-gray-300`}
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={1.5}
              d={STAR_SVG_PATH}
            />
          </svg>
        );
      })}
    </div>
    {!hideNumber && (
      <span className="ml-2 font-mono font-bold text-gray-500 text-lg w-8">
        {value.toFixed(1)}
      </span>
    )}
  </div>
);
