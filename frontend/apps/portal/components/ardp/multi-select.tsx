"use client";

import { ChevronDownIcon, XIcon } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

/**
 * 값 하나를 켜고 끈 결과.
 *
 * @remarks
 * 결과는 선택 순서가 아니라 `values` 순서를 따른다. 순서가 클릭 이력에 따라
 * 달라지면 같은 선택인데도 태그 배치가 매번 바뀐다.
 *
 * @param values - 전체 옵션의 값 목록
 * @param selected - 현재 선택된 값
 * @param target - 켜고 끌 값
 */
export function toggleValue(values: string[], selected: string[], target: string): string[] {
  if (selected.includes(target)) return selected.filter((item) => item !== target);
  const next = new Set([...selected, target]);
  return values.filter((item) => next.has(item));
}

/** {@link MultiSelect}의 props. */
export interface MultiSelectProps<T> {
  /** 읽기만 한다. `as const` 로 선언한 선택지를 복사 없이 넘기기 위해 `readonly`. */
  options: readonly T[];
  /** 선택된 값. 정렬은 {@link MultiSelectProps.options} 순서를 따른다. */
  value: string[];
  onValueChange: (value: string[]) => void;
  getOptionValue: (option: T) => string;
  getOptionLabel: (option: T) => string;
  placeholder?: string;
  searchPlaceholder?: string;
  emptyMessage?: string;
  /** Trigger에 표시할 최대 태그 수. 초과분은 `+N`으로 축약. */
  maxVisibleTags?: number;
  disabled?: boolean;
  /** Trigger에 적용. */
  className?: string;
  popoverClassName?: string;
  showSearch?: boolean;
  showClearAll?: boolean;
  clearAllLabel?: string;
  /**
   * 적용 버튼을 눌러야 `onValueChange` 를 호출할지 여부.
   *
   * @remarks
   * 조회 조건처럼 선택 한 번마다 요청이 나가면 곤란한 자리에 사용. 팝오버를 닫거나
   * `Escape` 를 누르면 적용하지 않은 선택은 버린다.
   */
  applyOnConfirm?: boolean;
  applyLabel?: string;
  isOptionDisabled?: (option: T) => boolean;
  /** 옵션 행의 표시만 대체. 선택 로직은 그대로 유지. */
  renderOption?: (option: T, selected: boolean) => React.ReactNode;
  /** 태그의 표시만 대체. 제거는 전달받은 `onRemove`를 호출. */
  renderTag?: (option: T, onRemove: () => void) => React.ReactNode;
}

/**
 * 여러 옵션을 선택하는 controlled 컴포넌트.
 *
 * @remarks
 * 선택값은 내부 state로 보관하지 않는다. Popover 열림 여부와 검색어만 내부 state.
 *
 * 옵션 데이터 구조를 강제하지 않으므로 `getOptionValue`·`getOptionLabel`로 값과
 * 표시를 꺼낸다. 검색도 이 둘을 대상으로 하며, `renderOption`을 넘겨도 검색 기준은
 * 변하지 않는다.
 *
 * `applyOnConfirm`을 켜면 적용 버튼을 누를 때만 `onValueChange`를 호출한다. 이때
 * 팝오버 안의 선택은 임시값이라 Trigger 태그는 적용된 값만 표시한다.
 *
 * @example
 * ```tsx
 * <MultiSelect
 *   options={domains}
 *   value={selected}
 *   onValueChange={setSelected}
 *   getOptionValue={(item) => item.code}
 *   getOptionLabel={(item) => item.name}
 * />
 * ```
 */
export function MultiSelect<T>({
  options,
  value,
  onValueChange,
  getOptionValue,
  getOptionLabel,
  placeholder = "선택",
  searchPlaceholder = "검색",
  emptyMessage = "검색 결과가 없습니다.",
  maxVisibleTags = 2,
  disabled = false,
  className,
  popoverClassName,
  showSearch = true,
  showClearAll = true,
  clearAllLabel = "전체 해제",
  applyOnConfirm = false,
  applyLabel = "적용",
  isOptionDisabled,
  renderOption,
  renderTag,
}: MultiSelectProps<T>) {
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState("");
  // 키보드 이동 중인 행. 마우스 hover와 겹치지 않도록 인덱스로만 관리.
  const [activeIndex, setActiveIndex] = React.useState(0);
  const listRef = React.useRef<HTMLDivElement>(null);

  // 적용 전까지의 선택. applyOnConfirm 이 아니면 쓰지 않는다.
  const [draft, setDraft] = React.useState(value);

  // 팝오버가 열릴 때마다 바깥 값으로 되돌린다. 지난번에 적용하지 않고 닫은 선택이
  // 남아 있으면 다음에 열었을 때 실제 조건과 다른 상태로 보인다.
  React.useEffect(() => {
    if (open) setDraft(value);
  }, [open, value]);

  // 태그 제거처럼 팝오버 밖에서 일어나는 변경은 항상 즉시 반영한다.
  const current = applyOnConfirm && open ? draft : value;
  const commit = applyOnConfirm && open ? setDraft : onValueChange;

  const selectedSet = React.useMemo(() => new Set(current), [current]);

  // 선택 순서가 아니라 options 순서로 표시. 같은 선택이면 항상 같은 배열이 되어야
  // 태그 위치가 클릭마다 흔들리지 않는다.
  const selectedOptions = React.useMemo(
    () => options.filter((option) => selectedSet.has(getOptionValue(option))),
    [options, selectedSet, getOptionValue],
  );

  const filtered = React.useMemo(() => {
    const keyword = query.trim().toLowerCase();
    if (!keyword) return options;
    return options.filter((option) => {
      const label = getOptionLabel(option).toLowerCase();
      const optionValue = getOptionValue(option).toLowerCase();
      return label.includes(keyword) || optionValue.includes(keyword);
    });
  }, [options, query, getOptionLabel, getOptionValue]);

  React.useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  const toggle = React.useCallback(
    (option: T) => {
      if (isOptionDisabled?.(option)) return;
      commit(toggleValue(options.map(getOptionValue), current, getOptionValue(option)));
    },
    [isOptionDisabled, getOptionValue, current, options, commit],
  );

  const remove = React.useCallback(
    (optionValue: string) => {
      onValueChange(value.filter((item) => item !== optionValue));
    },
    [onValueChange, value],
  );

  // Trigger 는 적용된 값만 보여준다. 팝오버에서 고르는 중인 값이 태그로 나오면
  // 적용하지 않고 닫았을 때 화면과 실제 조건이 어긋난다.
  const appliedOptions = React.useMemo(() => {
    if (!applyOnConfirm) return selectedOptions;
    const applied = new Set(value);
    return options.filter((option) => applied.has(getOptionValue(option)));
  }, [applyOnConfirm, selectedOptions, value, options, getOptionValue]);

  const visibleTags = appliedOptions.slice(0, maxVisibleTags);
  const hiddenCount = appliedOptions.length - visibleTags.length;

  const apply = () => {
    onValueChange(draft);
    setOpen(false);
  };

  const moveActive = (delta: number) => {
    if (filtered.length === 0) return;
    const next = (activeIndex + delta + filtered.length) % filtered.length;
    setActiveIndex(next);
    listRef.current?.querySelector(`[data-index="${next}"]`)?.scrollIntoView({ block: "nearest" });
  };

  const handleListKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      moveActive(1);
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      moveActive(-1);
      return;
    }
    // 적용 방식일 때는 목록을 벗어나지 않고 확정할 수단이 필요하다.
    if (applyOnConfirm && event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
      event.preventDefault();
      apply();
      return;
    }
    // Space는 검색 입력에서 공백 문자로 쓰이므로 Enter만 선택으로 받는다.
    if (event.key === "Enter") {
      event.preventDefault();
      const option = filtered[activeIndex];
      if (option) toggle(option);
    }
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          disabled={disabled}
          aria-haspopup="listbox"
          className={cn(
            "hover:text-foreground dark:bg-input/30 dark:hover:bg-input/50 h-9 w-full justify-between gap-2 bg-transparent px-3 font-normal hover:bg-transparent",
            className,
          )}
        >
          {/* min-w-0이 없으면 태그가 늘어날 때 Trigger 폭이 부모를 넘어선다. */}
          <span className="flex min-w-0 flex-1 items-center gap-1 overflow-hidden">
            {appliedOptions.length === 0 ? (
              <span className="text-muted-foreground truncate">{placeholder}</span>
            ) : (
              <>
                {visibleTags.map((option) => {
                  const optionValue = getOptionValue(option);
                  const onRemove = () => remove(optionValue);
                  return renderTag ? (
                    <React.Fragment key={optionValue}>{renderTag(option, onRemove)}</React.Fragment>
                  ) : (
                    <span
                      key={optionValue}
                      className="bg-secondary text-secondary-foreground flex min-w-0 items-center gap-1 rounded-md border px-1.5 py-0.5 text-xs"
                    >
                      <span className="truncate">{getOptionLabel(option)}</span>
                      {/* Trigger 안의 button은 중첩이 되므로 span에 역할을 준다. */}
                      <span
                        role="button"
                        tabIndex={-1}
                        aria-label={`${getOptionLabel(option)} 선택 해제`}
                        className="hover:text-foreground focus-visible:ring-ring/50 shrink-0 rounded-sm outline-none focus-visible:ring-2"
                        onClick={(event) => {
                          // Trigger로 전파되면 Popover가 열린다.
                          event.stopPropagation();
                          onRemove();
                        }}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            event.stopPropagation();
                            onRemove();
                          }
                        }}
                      >
                        <XIcon className="size-3" />
                      </span>
                    </span>
                  );
                })}
                {hiddenCount > 0 && (
                  <span className="text-muted-foreground shrink-0 text-xs">+{hiddenCount}</span>
                )}
              </>
            )}
          </span>
          <ChevronDownIcon className="size-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>

      <PopoverContent
        align="start"
        // Trigger 폭에 맞춘다. 옵션이 길어도 팝오버가 넓어지지 않는다.
        className={cn("w-(--radix-popover-trigger-width) min-w-56 p-0", popoverClassName)}
        onKeyDown={handleListKeyDown}
      >
        {showSearch && (
          <div className="border-b p-2">
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={searchPlaceholder}
              className="h-8"
              // 팝오버가 열리면 바로 검색할 수 있어야 한다.
              autoFocus
            />
          </div>
        )}

        <div
          ref={listRef}
          role="listbox"
          aria-multiselectable
          className="max-h-60 overflow-y-auto p-1"
        >
          {filtered.length === 0 ? (
            <p className="text-muted-foreground py-6 text-center text-sm">{emptyMessage}</p>
          ) : (
            filtered.map((option, index) => {
              const optionValue = getOptionValue(option);
              const selected = selectedSet.has(optionValue);
              const optionDisabled = isOptionDisabled?.(option) ?? false;
              return (
                <div
                  key={optionValue}
                  role="option"
                  aria-selected={selected}
                  aria-disabled={optionDisabled}
                  data-index={index}
                  onClick={() => toggle(option)}
                  onMouseEnter={() => setActiveIndex(index)}
                  className={cn(
                    "flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm",
                    index === activeIndex && "bg-accent text-accent-foreground",
                    optionDisabled && "pointer-events-none opacity-50",
                  )}
                >
                  {renderOption ? (
                    renderOption(option, selected)
                  ) : (
                    <>
                      {/* 행 전체가 클릭 대상이므로 체크박스는 표시만 담당. */}
                      <Checkbox checked={selected} disabled={optionDisabled} tabIndex={-1} />
                      <span className="truncate">{getOptionLabel(option)}</span>
                    </>
                  )}
                </div>
              );
            })
          )}
        </div>

        {(showClearAll || applyOnConfirm) && (
          <div className="flex items-center justify-between gap-2 border-t p-1">
            {showClearAll ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={current.length === 0}
                onClick={() => commit([])}
                className="text-xs"
              >
                {clearAllLabel}
              </Button>
            ) : (
              <span />
            )}
            {applyOnConfirm && (
              <Button type="button" size="sm" onClick={apply} className="text-xs">
                {applyLabel}
              </Button>
            )}
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}
