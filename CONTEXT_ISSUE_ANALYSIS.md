# Context Not Being Maintained - Root Cause Analysis

## Problem

The sales assistant is not maintaining conversation context between messages. Each message is treated as a new conversation.

## Root Cause

We are using the **WRONG ENDPOINT**.

### Current Implementation (WRONG)
```python
POST https://api.openai.com/v1/chat/completions
Body: {
    "model": "gpt-4o-mini",
    "messages": [...],
    "store": true,  # This SAVES but does NOT RETRIEVE context
    "metadata": {"conversation_id": "conv_..."}
}
```

**Problem**: The `/v1/chat/completions` endpoint with `store: true` will **save** the conversation but **does NOT automatically retrieve** previous context.

### Correct Implementation (from KNIME working example)

**Step 1: Create conversation**
```python
POST https://api.openai.com/v1/conversations
Body: {}

Response: {
    "id": "conv_694b27d0fde48190a173178a99c3be7d0b2a0387a95b745f",
    "object": "conversation",
    "created_at": 1766533072
}
```

**Step 2: Send messages using /v1/responses**
```python
POST https://api.openai.com/v1/responses
Body: {
    "model": "gpt-4o-mini",
    "conversation": "conv_...",  # This is the key parameter
    "input": [
        {
            "role": "user",
            "content": [{"type": "text", "text": "..."}]
        }
    ]
}
```

**Why this works**: The `/v1/responses` endpoint with the `conversation` parameter **automatically retrieves and maintains** the full conversation history.

## Required Changes

### 1. Create conversation on first contact
When a new user starts a conversation, we need to:
```python
POST https://api.openai.com/v1/conversations
```
And store the returned `conversation_id` in our database.

### 2. Update send_to_assistant() function in utils.py

Change from:
```python
client.chat.completions.create(
    model="gpt-4o-mini",
    messages=messages,
    store=True,
    metadata={"conversation_id": conv_id}
)
```

To:
```python
import requests

response = requests.post(
    "https://api.openai.com/v1/responses",
    headers={
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json"
    },
    json={
        "model": "gpt-4o-mini",
        "conversation": conv_id,
        "input": [
            {
                "role": "user",
                "content": user_message_content
            }
        ],
        "tools": SALES_TOOLS,
        "tool_choice": "auto"
    }
)
```

### 3. Update response parsing

The `/v1/responses` endpoint returns a different structure:
```json
{
    "id": "...",
    "object": "response",
    "created_at": 1234567890,
    "output": [
        {
            "type": "message",
            "content": [
                {"type": "text", "text": "..."}
            ],
            "tool_calls": [...]  // if function calling
        }
    ]
}
```

We need to parse `response["output"][0]["content"]` instead of `response.choices[0].message.content`.

### 4. Update function calling handling

Tool calls are in:
```python
response["output"][0]["tool_calls"]
```

And results are sent back as:
```python
{
    "conversation": conv_id,
    "input": [{
        "role": "tool",
        "content": [
            {
                "type": "function",
                "tool_call_id": "...",
                "content": "..."
            }
        ]
    }]
}
```

## Benefits of This Change

1. ✅ **Context WILL be maintained** - OpenAI handles it natively
2. ✅ **Simpler code** - No manual history management needed
3. ✅ **No context overflow** - OpenAI manages token limits internally
4. ✅ **Proven to work** - This is how KNIME successfully maintains context

## Next Steps

1. Create conversation creation endpoint wrapper
2. Rewrite `send_to_assistant()` to use `/v1/responses`
3. Update response parsing logic
4. Update function calling flow
5. Test conversation context retention

## Files to Modify

- `utils.py` - Main send_to_assistant() function (~200 lines to change)
- `database.py` - May need to ensure conversation_id is created via /v1/conversations endpoint
- Any other files that parse assistant responses

## Testing Plan

1. Start new conversation
2. Ask: "My business is called Agathos"
3. Send next message: "What did I just tell you?"
4. Expected: Assistant should remember "Agathos"
5. Currently: Assistant has no memory of previous message
