using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace GamePopupProduction
{
    // Attach to an always-active host; the CanvasGroup belongs to its popup child.
    public sealed class GamePopupController : MonoBehaviour
    {
        [SerializeField] private CanvasGroup modal;
        [SerializeField] private Button closeButton;
        [System.Serializable]
        private sealed class ActionButton
        {
            public Button button;
            public UnityEvent afterExit = new UnityEvent();
            [System.NonSerialized] public UnityAction listener;
        }
        [SerializeField] private ActionButton[] actions = new ActionButton[0];
        [SerializeField, Min(0f)] private float enterSeconds = 0.35f;
        [SerializeField, Min(0f)] private float exitSeconds = 0.22f;
        [SerializeField] private UnityEvent onEnter = new UnityEvent();
        [SerializeField] private UnityEvent onIdle = new UnityEvent();
        [SerializeField] private UnityEvent onExit = new UnityEvent();
        [SerializeField] private UnityEvent onDismissed = new UnityEvent();

        private enum Phase { Hidden, Entering, Idle, Exiting }
        private Phase phase;
        private GameObject previousSelection;
        private bool configured;

        private void Awake()
        {
            configured = modal && closeButton &&
                modal.transform != transform && modal.transform.IsChildOf(transform) &&
                closeButton.transform.IsChildOf(modal.transform);
            var assigned = new HashSet<Button> { closeButton };
            foreach (var action in actions)
            {
                if (action == null || !action.button || !modal ||
                    !action.button.transform.IsChildOf(modal.transform) || !assigned.Add(action.button))
                {
                    configured = false;
                    break;
                }
                action.listener = () => BeginExit(action.afterExit, false);
            }
            if (!configured)
            {
                Debug.LogError("Assign a separate popup child, its close button, and its distinct action buttons.", this);
                enabled = false;
                return;
            }
            Hide();
        }

        private void OnEnable()
        {
            if (!configured) return;
            closeButton.onClick.AddListener(Cancel);
            foreach (var action in actions) action.button.onClick.AddListener(action.listener);
        }

        private void OnDisable()
        {
            if (!configured) return;
            closeButton.onClick.RemoveListener(Cancel);
            foreach (var action in actions) action.button.onClick.RemoveListener(action.listener);
            StopAllCoroutines();
            Hide();
            RestoreFocus();
        }

        public void Open()
        {
            if (!isActiveAndEnabled || !configured || phase != Phase.Hidden) return;
            previousSelection = EventSystem.current ? EventSystem.current.currentSelectedGameObject : null;
            phase = Phase.Entering;
            modal.gameObject.SetActive(true);
            modal.blocksRaycasts = true;
            modal.interactable = false;
            onEnter.Invoke();
            if (phase == Phase.Entering) StartCoroutine(Enter());
        }

        public void Cancel() { BeginExit(onDismissed, true); }

        private IEnumerator Enter()
        {
            yield return Fade(1f, enterSeconds);
            if (phase != Phase.Entering) yield break;
            phase = Phase.Idle;
            modal.interactable = true;
            if (EventSystem.current) EventSystem.current.SetSelectedGameObject(closeButton.gameObject);
            onIdle.Invoke();
        }

        private void BeginExit(UnityEvent afterExit, bool canCancelEntry)
        {
            if (phase != Phase.Idle && !(phase == Phase.Entering && canCancelEntry)) return;
            StopAllCoroutines();
            phase = Phase.Exiting;
            modal.interactable = false;
            onExit.Invoke();
            if (phase == Phase.Exiting) StartCoroutine(Exit(afterExit));
        }

        private IEnumerator Exit(UnityEvent afterExit)
        {
            yield return Fade(0f, exitSeconds);
            Hide();
            RestoreFocus();
            afterExit?.Invoke();
        }

        private IEnumerator Fade(float target, float seconds)
        {
            float start = modal.alpha;
            float elapsed = 0f;
            while (elapsed < seconds)
            {
                elapsed += Time.unscaledDeltaTime;
                modal.alpha = Mathf.Lerp(start, target, Mathf.SmoothStep(0f, 1f, elapsed / seconds));
                yield return null;
            }
            modal.alpha = target;
        }

        private void Hide()
        {
            phase = Phase.Hidden;
            modal.interactable = false;
            modal.blocksRaycasts = false;
            modal.alpha = 0f;
            modal.gameObject.SetActive(false);
        }

        private void RestoreFocus()
        {
            if (previousSelection && previousSelection.activeInHierarchy && EventSystem.current)
                EventSystem.current.SetSelectedGameObject(previousSelection);
            previousSelection = null;
        }
    }
}
