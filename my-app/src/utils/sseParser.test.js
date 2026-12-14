import { TextDecoder, TextEncoder } from 'util';
import { readEvents } from './sseParser';

global.TextDecoder = TextDecoder;

function bytes(text) {
    const data = new TextEncoder().encode(text);
    let index = 0;
    const reader = {
        read: async () => index < data.length ? { value: data.slice(index, ++index) } : { done: true },
        cancel: async () => {}, releaseLock: jest.fn(),
    };
    return { getReader: () => reader };
}

test('按字节分片，处理中文、CRLF、注释心跳和多行 data', async () => {
    const body = bytes(': ping\r\n\r\nevent: delta\r\ndata: {"text":\r\ndata: "中文"}\r\n\r\nevent: done\ndata: {}\n\n');
    const emit = jest.fn();
    await readEvents(body, emit);
    expect(emit.mock.calls).toEqual([['delta', { text: '中文' }], ['done', {}]]);
    expect(body.getReader().releaseLock).toHaveBeenCalled();
});

test.each(['event: delta\ndata: {"text":"开头"}\n\n', 'event: error\ndata: {"message":"失败"}\n\n'])(
    '断流和服务端错误必须结束为失败 %s', async input => {
        await expect(readEvents(bytes(input), jest.fn())).rejects.toHaveProperty('chatError');
    });
