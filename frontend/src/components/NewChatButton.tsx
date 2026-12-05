export function NewChatButton({
  onReset,
  disabled,
}: {
  onReset: () => void | Promise<void>;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className="button button--ghost"
      onClick={() => void onReset()}
      disabled={disabled}
    >
      New chat
    </button>
  );
}
