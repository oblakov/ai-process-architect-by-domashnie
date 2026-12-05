package domashnie.aiprocessarchitect.services;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import com.openai.client.OpenAIClient;
import com.openai.client.okhttp.OpenAIOkHttpClient;
import com.openai.models.ChatModel;
import com.openai.models.chat.completions.ChatCompletionCreateParams;
import domashnie.aiprocessarchitect.dto.CalculationResponse;

import tools.jackson.databind.JsonNode;
@Service
public class AIAnalysisService {

    private final OpenAIClient client;

    public AIAnalysisService(@Value("${GROQ_API_KEY}") String apiKey){
        client = OpenAIOkHttpClient.builder()
                .apiKey(apiKey)
                .baseUrl("https://api.groq.com/openai/v1")
                .build();
    }

    public String analyze(JsonNode process,CalculationResponse result){

        String prompt = """
        
Ты — AI-архитектор бизнес-процессов.

Твоя задача — проанализировать бизнес-процесс As-Is и предложить оптимизацию To-Be.

На вход ты получаешь:
1. Исходный бизнес-процесс As-Is в JSON.
2. Рассчитанные показатели As-Is.

Проанализируй каждый этап процесса и предложи обоснованные улучшения.

ПРАВИЛА:

1. Не изменяй структуру процесса, порядок этапов, их идентификаторы, роли и связи.

2. Не добавляй и не удаляй этапы.

3. Выбирай технологию только из списка:
- manual
- none
- rpa
- rules_api
- classic_ml
- ocr_llm_human_review
- llm_assistant
- template_automation

4. Учитывай automation_policy исходного этапа:

allow:
Автоматизация разрешена.

human_review:
Автоматизация разрешена только при обязательном контроле человека.
Если предложена автоматизация, обязательно добавь human_control — непустую строку с описанием того, кто и как проверяет результат.

manual_only:
Автоматизация выполнения запрещена.
Разрешены только технологии manual и none.
Не сокращай processing_min этого этапа за счёт автоматизации.

5. Не предлагай автоматизацию без необходимости.
Если этап уже оптимален, не включай его в step_overrides.

6. Используй processing_factor для изменения активного времени.
Например, 0.7 означает сокращение времени на 30%.

7. Используй waiting_factor только при наличии отдельного обоснования сокращения ожидания.
Не считай, что ускорение обработки автоматически сокращает очередь.

8. Для каждого изменения времени обязательно указывай соответствующее объяснение:
- processing_factor или processing_min → processing_assumption
- waiting_factor или waiting_min → waiting_assumption

9. Не указывай processing_factor и processing_min одновременно.
Не указывай waiting_factor и waiting_min одновременно.

10. Коэффициенты и значения времени должны быть неотрицательными числами.

11. Все предлагаемые коэффициенты являются гипотезами, а не доказанными результатами.

12. Выбирай подходящую технологию:
- rules_api — проверки по чётким правилам и API.
- rpa — повторяющиеся действия в интерфейсах.
- classic_ml — задачи прогнозирования и классификации.
- ocr_llm_human_review — обработка документов с обязательной проверкой человеком.
- llm_assistant — помощь сотруднику при работе с текстом.
- template_automation — шаблонные операции.
- manual или none — если автоматизация не нужна или запрещена.

ФОРМАТ ОТВЕТА:

Верни исключительно один полноценный JSON-объект следующей структуры:

{
  "scenario_id": "S1",
  "process_id": "ID исходного процесса",
  "name": "Название оптимизированного процесса",
  "step_overrides": [
    {
      "step_id": "ID существующего этапа",
      "technology": "rpa",
      "rationale": "Обоснование выбора технологии",
      "processing_factor": 0.7,
      "processing_assumption": "Обоснование сокращения активного времени"
    }
  ]
}

Дополнительные поля этапа:
- waiting_factor
- waiting_min
- waiting_assumption
- processing_min
- human_control

Добавляй их только при необходимости и с соблюдением правил.

Поле human_control, если присутствует, всегда должно быть непустой строкой.
Никогда не используй для него true, false, null или число.

Если улучшений не требуется, верни step_overrides как пустой массив [].

КРИТИЧЕСКИ ВАЖНО:

- Корневой элемент ответа должен быть JSON-объектом, начинающимся с { и заканчивающимся }.
- Не возвращай массив или строку, содержащую JSON.
- Не оборачивай JSON в кавычки.
- Не используй Markdown и блоки ```json.
- Не пиши ничего до или после JSON.
- Не добавляй поля, отсутствующие в описанном формате.
- Пиши краткие, но содержательные rationale и assumption.
- Возвращай полный, синтаксически корректный JSON.
- Все строки должны иметь закрывающие кавычки.
- Используй русский язык

        """;

        ChatCompletionCreateParams params = ChatCompletionCreateParams.builder()
                .model(ChatModel.of("openai/gpt-oss-20b"))
                .addSystemMessage(prompt)
                .addUserMessage(process.toString())
                .addUserMessage(result.toString())
                .build();

        var response = client.chat().completions().create(params);

        return response.choices().get(0).message().content().orElse("Ответ не получен");
    }
}