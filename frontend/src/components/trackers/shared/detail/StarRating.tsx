import React, {
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from 'react';
import { ReadonlyStarRating, STAR_SVG_PATH } from './ReadonlyStarRating';

interface StarRatingProps {
  value: number; // 0.0 to 5.0
  onChange?: (val: number) => void;
  readonly?: boolean;
  hideNumber?: boolean;
  size?: 'sm' | 'md' | 'lg' | 'xl';
  iconClassName?: string;
  activeColorClass?: string;
  gapClassName?: string;
}

const SIZE_MAP = {
  sm: 'w-4 h-4',
  md: 'w-5 h-5',
  lg: 'w-6 h-6',
  xl: 'w-7 h-7',
};

const STAR_PATH = STAR_SVG_PATH;

interface DragSession {
  pointerId: number;
  startX: number;
  hasDragged: boolean;
}

const InteractiveStarRating: React.FC<StarRatingProps> = ({
  value,
  onChange,
  hideNumber = false,
  size,
  iconClassName,
  activeColorClass = 'text-yellow-400',
  gapClassName = 'gap-1',
}) => {
  const [hoverValue, setHoverValue] = useState<number | null>(null);
  const [dragValue, setDragValue] = useState<number | null>(null);
  const baseGradientId = useId();
  const starsContainerRef = useRef<HTMLDivElement>(null);
  const starSlotRefs = useRef<Array<HTMLDivElement | null>>([]);
  const dragSessionRef = useRef<DragSession | null>(null);

  const isInteractive = true;
  const finalIconClass = iconClassName || (size ? SIZE_MAP[size] : 'w-7 h-7');

  const displayValue =
    dragValue !== null ? dragValue : hoverValue !== null ? hoverValue : value;

  // Calcola il valore (0.0 .. 5.0 a passi di 0.5) in modo geometricamente esatto
  // a partire dalla posizione X del puntatore rispetto ai 5 slot stella.
  const calculateValueFromClientX = (
    clientX: number,
    allowZeroOnLeftEdge: boolean
  ): number => {
    const rects = starSlotRefs.current
      .slice(0, 5)
      .map((el) => el?.getBoundingClientRect() ?? null);

    const firstRect = rects[0];
    const lastRect = rects[4];

    if (!firstRect || !lastRect) {
      const containerRect = starsContainerRef.current?.getBoundingClientRect();
      if (!containerRect || containerRect.width <= 0) return value;
      const ratio = (clientX - containerRect.left) / containerRect.width;
      const clamped = Math.max(0, Math.min(1, ratio));
      const stepped = Math.ceil(clamped * 10) / 2;
      return allowZeroOnLeftEdge && ratio < -0.05 ? 0 : Math.max(0.5, stepped);
    }

    if (clientX < firstRect.left) {
      if (allowZeroOnLeftEdge && clientX < firstRect.left - firstRect.width * 0.25) {
        return 0;
      }
      return 0.5;
    }

    if (clientX >= lastRect.right) {
      return 5;
    }

    for (let i = 0; i < 5; i += 1) {
      const rect = rects[i];
      if (!rect) continue;

      if (clientX >= rect.left && clientX <= rect.right) {
        const offsetX = clientX - rect.left;
        return offsetX < rect.width / 2 ? i + 0.5 : i + 1;
      }

      const nextRect = rects[i + 1];
      if (nextRect && clientX > rect.right && clientX < nextRect.left) {
        const gapMidpoint = (rect.right + nextRect.left) / 2;
        return clientX < gapMidpoint ? i + 1 : i + 1.5;
      }
    }

    return value;
  };

  const handlePointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (!isInteractive) return;
    if (e.pointerType === 'mouse' && e.button !== 0) return;

    e.stopPropagation();

    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      // Fallback sicuro se la WebView non supporta pointer capture su questo tipo di evento
    }

    dragSessionRef.current = {
      pointerId: e.pointerId,
      startX: e.clientX,
      hasDragged: false,
    };

    const nextVal = calculateValueFromClientX(e.clientX, false);
    setDragValue(nextVal);
    setHoverValue(null);
  };

  const handlePointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (!isInteractive) return;

    const session = dragSessionRef.current;
    if (session && session.pointerId === e.pointerId) {
      e.stopPropagation();
      if (!session.hasDragged && Math.abs(e.clientX - session.startX) > 6) {
        session.hasDragged = true;
      }
      const nextVal = calculateValueFromClientX(e.clientX, true);
      setDragValue(nextVal);
      return;
    }

    if (e.pointerType === 'mouse') {
      setHoverValue(calculateValueFromClientX(e.clientX, false));
    }
  };

  const handlePointerUp = (e: PointerEvent<HTMLDivElement>) => {
    if (!isInteractive || !onChange) return;

    const session = dragSessionRef.current;
    if (!session || session.pointerId !== e.pointerId) return;

    e.stopPropagation();
    try {
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
    } catch {
      // Ignora eventuale stato capture già rilasciato
    }

    const finalVal = calculateValueFromClientX(e.clientX, session.hasDragged);
    const shouldToggleOff = !session.hasDragged && finalVal === value;

    dragSessionRef.current = null;
    setDragValue(null);
    setHoverValue(null);
    onChange(shouldToggleOff ? 0 : finalVal);
  };

  const handlePointerCancel = (e: PointerEvent<HTMLDivElement>) => {
    const session = dragSessionRef.current;
    if (session && session.pointerId === e.pointerId) {
      try {
        if (e.currentTarget.hasPointerCapture(e.pointerId)) {
          e.currentTarget.releasePointerCapture(e.pointerId);
        }
      } catch {
        // Ignora
      }
      dragSessionRef.current = null;
      setDragValue(null);
      setHoverValue(null);
    }
  };

  const handlePointerLeave = (e: PointerEvent<HTMLDivElement>) => {
    if (!isInteractive) return;
    if (!dragSessionRef.current && e.pointerType === 'mouse') {
      setHoverValue(null);
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!isInteractive || !onChange) return;
    if (e.key === 'ArrowRight' || e.key === 'ArrowUp') {
      e.preventDefault();
      onChange(Math.min(5, Math.round((value + 0.5) * 2) / 2));
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') {
      e.preventDefault();
      onChange(Math.max(0, Math.round((value - 0.5) * 2) / 2));
    } else if (e.key === 'Home') {
      e.preventDefault();
      onChange(0);
    } else if (e.key === 'End') {
      e.preventDefault();
      onChange(5);
    }
  };

  return (
    <div className="inline-flex items-center select-none">
      <div
        ref={starsContainerRef}
        role={isInteractive ? 'slider' : undefined}
        tabIndex={isInteractive ? 0 : undefined}
        aria-label={isInteractive ? 'Valutazione in stelle' : undefined}
        aria-valuemin={isInteractive ? 0 : undefined}
        aria-valuemax={isInteractive ? 5 : undefined}
        aria-valuenow={isInteractive ? value : undefined}
        aria-valuetext={isInteractive ? `${value} su 5 stelle` : undefined}
        className={`flex items-center ${gapClassName} ${
          isInteractive ? 'cursor-pointer touch-none py-1 px-1 -mx-1 rounded-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400' : ''
        }`}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerCancel}
        onPointerLeave={handlePointerLeave}
        onKeyDown={handleKeyDown}
      >
        {[0, 1, 2, 3, 4].map((index) => {
          const starValue = index + 1;

          let fillClass = 'text-gray-300';
          let starIcon = (
            <svg className={finalIconClass} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d={STAR_PATH} />
            </svg>
          );

          if (displayValue >= starValue) {
            fillClass = activeColorClass;
            starIcon = (
              <svg className={finalIconClass} fill="currentColor" viewBox="0 0 24 24">
                <path d={STAR_PATH} />
              </svg>
            );
          } else if (displayValue >= starValue - 0.5) {
            fillClass = activeColorClass;
            starIcon = (
              <svg className={finalIconClass} viewBox="0 0 24 24">
                <defs>
                  <linearGradient id={`${baseGradientId}-${index}`} x1="0" x2="100%" y1="0" y2="0">
                    <stop offset="50%" stopColor="currentColor" />
                    <stop offset="50%" stopColor="transparent" stopOpacity="1" />
                  </linearGradient>
                </defs>
                <path
                  fill={`url(#${baseGradientId}-${index})`}
                  stroke="currentColor"
                  strokeWidth="1.5"
                  className="text-gray-300"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d={STAR_PATH}
                />
              </svg>
            );
          }

          return (
            <div
              key={index}
              ref={(el) => {
                starSlotRefs.current[index] = el;
              }}
              className={`shrink-0 pointer-events-none ${fillClass}`}
            >
              {starIcon}
            </div>
          );
        })}
      </div>
      {!hideNumber && (
        <span className="ml-2 font-mono font-bold text-gray-500 text-lg w-8">
          {displayValue.toFixed(1)}
        </span>
      )}
    </div>
  );
};

export const StarRating: React.FC<StarRatingProps> = (props) => {
  const {
    value,
    onChange,
    readonly = false,
    hideNumber = false,
    size,
    iconClassName,
    activeColorClass = 'text-yellow-400',
    gapClassName = 'gap-1',
  } = props;

  if (readonly || !onChange) {
    const finalIconClass = iconClassName || (size ? SIZE_MAP[size] : 'w-7 h-7');
    return (
      <ReadonlyStarRating
        value={value}
        hideNumber={hideNumber}
        finalIconClass={finalIconClass}
        activeColorClass={activeColorClass}
        gapClassName={gapClassName}
      />
    );
  }

  return <InteractiveStarRating {...props} />;
};
