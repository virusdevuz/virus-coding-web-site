(function () {
  const form = document.getElementById("submission-form");
  if (!form) return;
  const container = document.getElementById("topics-editor");
  const payloadInput = document.getElementById("submission-payload");
  const addTopicButton = document.getElementById("add-topic");
  if (!container || !payloadInput) return;

  let data = { topics: [] };
  try {
    const parsed = JSON.parse(payloadInput.value || "{}");
    if (parsed && Array.isArray(parsed.topics)) data = parsed;
  } catch (error) {
    data = { topics: [] };
  }

  const blankQuestion = () => ({ text: "", options: ["", "", "", ""], correct: 0, explanation: "" });
  const blankTopic = () => ({ title: "", content: "", questions: [blankQuestion(), blankQuestion(), blankQuestion()] });

  if (!data.topics.length) data.topics.push(blankTopic());

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  const field = (label, value, onInput, multiline = false) => {
    const group = el("div", "form-group");
    group.appendChild(el("label", "form-label", label));
    const input = multiline ? el("textarea", "glass-input") : el("input", "glass-input");
    if (multiline) input.rows = 5;
    else input.type = "text";
    input.value = value || "";
    input.addEventListener("input", () => onInput(input.value));
    group.appendChild(input);
    return { group, input };
  };

  const render = () => {
    container.replaceChildren();
    data.topics.forEach((topic, topicIndex) => {
      const card = el("div", "glass-card mt-2 topic-editor");
      const head = el("div", "flex-between mb-2");
      head.appendChild(el("strong", "", `Mavzu ${topicIndex + 1}`));
      if (data.topics.length > 1) {
        const removeTopic = el("button", "btn btn-ghost btn-sm", "Mavzuni o‘chirish");
        removeTopic.type = "button";
        removeTopic.addEventListener("click", () => {
          data.topics.splice(topicIndex, 1);
          render();
        });
        head.appendChild(removeTopic);
      }
      card.appendChild(head);

      const title = field("Mavzu nomi", topic.title, (value) => { topic.title = value; });
      const content = field("Mavzu matni (asosiy)", topic.content, (value) => { topic.content = value; }, true);
      card.appendChild(title.group);
      card.appendChild(content.group);

      const questionsWrap = el("div", "mt-2");
      card.appendChild(questionsWrap);
      topic.questions.forEach((question, questionIndex) => {
        const qCard = el("div", "surface-soft", "");
        qCard.style.padding = ".8rem";
        qCard.style.marginBottom = ".7rem";
        const qHead = el("div", "flex-between mb-1");
        qHead.appendChild(el("strong", "", `Test ${questionIndex + 1}`));
        if (topic.questions.length > 3) {
          const removeQuestion = el("button", "btn btn-ghost btn-sm", "Testni o‘chirish");
          removeQuestion.type = "button";
          removeQuestion.addEventListener("click", () => {
            topic.questions.splice(questionIndex, 1);
            render();
          });
          qHead.appendChild(removeQuestion);
        }
        qCard.appendChild(qHead);
        const qText = field("Savol", question.text, (value) => { question.text = value; }, true);
        qCard.appendChild(qText.group);
        const optionsGrid = el("div", "grid-2", "");
        optionsGrid.style.gap = ".5rem";
        question.options.forEach((option, optionIndex) => {
          const optionField = field(`Variant ${optionIndex + 1}`, option, (value) => {
            question.options[optionIndex] = value;
          });
          optionsGrid.appendChild(optionField.group);
        });
        qCard.appendChild(optionsGrid);
        const correctGroup = el("div", "form-group");
        correctGroup.appendChild(el("label", "form-label", "To‘g‘ri javob"));
        const correct = el("select", "glass-input glass-select");
        question.options.forEach((option, optionIndex) => {
          const choice = el("option", "", `Variant ${optionIndex + 1}`);
          choice.value = String(optionIndex);
          choice.selected = Number(question.correct) === optionIndex;
          correct.appendChild(choice);
        });
        correct.addEventListener("change", () => { question.correct = Number(correct.value); });
        correctGroup.appendChild(correct);
        qCard.appendChild(correctGroup);
        const explanation = field("Izoh (ixtiyoriy)", question.explanation, (value) => { question.explanation = value; });
        qCard.appendChild(explanation.group);
        questionsWrap.appendChild(qCard);
      });

      const addQuestion = el("button", "btn btn-ghost btn-sm", "+ Test qo‘shish (kamida 3 ta)");
      addQuestion.type = "button";
      addQuestion.addEventListener("click", () => {
        topic.questions.push(blankQuestion());
        render();
      });
      card.appendChild(addQuestion);
      container.appendChild(card);
    });
  };

  addTopicButton?.addEventListener("click", () => {
    data.topics.push(blankTopic());
    render();
  });

  form.addEventListener("submit", () => {
    payloadInput.value = JSON.stringify(data);
  });

  render();
})();
