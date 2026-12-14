// 流的读取边界可能落在汉字、换行符或事件中间。
export async function readEvents(body, onEvent) {
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let event = '';
    let data = [];
    try {
        for (;;) {
            const { value, done } = await reader.read();
            buffer += decoder.decode(value, { stream: !done });
            let end;
            while ((end = buffer.indexOf('\n')) !== -1) {
                const line = buffer.slice(0, end).replace(/\r$/, '');
                buffer = buffer.slice(end + 1);
                if (line.startsWith('event:')) event = line.slice(6).trim();
                if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''));
                if (!line) {
                    if (data.length) {
                        const item = JSON.parse(data.join('\n'));
                        if (event === 'error') throw Object.assign(new Error(), { chatError: item.message });
                        onEvent(event, item);
                        if (event === 'done') return;
                    }
                    data = [];
                    event = '';
                }
            }
            if (done) throw Object.assign(new Error(), { chatError: '连接中断，本轮未完成，请重试。' });
        }
    } finally {
        await reader.cancel().catch(() => {});
        reader.releaseLock();
    }
}
