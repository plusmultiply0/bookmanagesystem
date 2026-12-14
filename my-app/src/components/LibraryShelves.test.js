import '@testing-library/jest-dom';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { getNewBooks, getPopularBooks } from '../api/books';
import LibraryShelves from './LibraryShelves';

jest.mock('../api/books', () => ({
    baseURL: 'http://127.0.0.1:5000',
    getNewBooks: jest.fn(),
    getPopularBooks: jest.fn(),
}));

const book = {
    key: 1, name: '球状闪电', author: '刘慈欣', isbn: '97812345',
    publish: '示例出版社', pubdate: '2020', number: 2, intro: '一本科幻小说。',
};

function renderShelves() {
    return render(<MemoryRouter><LibraryShelves /></MemoryRouter>);
}

beforeAll(() => {
    const getStyle = window.getComputedStyle;
    window.getComputedStyle = element => getStyle(element);
});

test('热门书单保留接口顺序并限制为六本，详情展示库存及馆藏链接', async () => {
    getPopularBooks.mockResolvedValue({ data: Array.from({ length: 8 }, (_, index) => ({
        ...book, key: index, name: book.name + index,
    })) });
    getNewBooks.mockResolvedValue({ data: [] });
    renderShelves();
    expect(await screen.findByText('暂无新书速递')).toBeInTheDocument();
    const popular = within(screen.getByRole('region', { name: '热门借阅' }));
    expect(popular.getAllByRole('listitem')).toHaveLength(6);
    const first = popular.getAllByRole('button')[0];
    expect(first).toHaveTextContent('球状闪电0');
    fireEvent.click(first);
    const detail = within(await screen.findByRole('dialog'));
    expect(detail.getByText('可借 2 本')).toBeInTheDocument();
    expect(detail.getByText(book.intro)).toBeInTheDocument();
    expect(detail.getByRole('link')).toHaveAttribute('href', '/preview/books?q=' + encodeURIComponent('球状闪电0'));
});

test('新书加载失败可以单独重试，图片缺失仍能查看书名和库存', async () => {
    getPopularBooks.mockResolvedValue({ data: [] });
    getNewBooks.mockRejectedValueOnce(new Error()).mockResolvedValueOnce({ data: [{ ...book, number: 0 }] });
    renderShelves();
    fireEvent.click(await screen.findByText('重新加载'));
    const item = await screen.findByRole('button', { name: '查看《球状闪电》详情' });
    expect(getPopularBooks).toHaveBeenCalledTimes(1);
    expect(getNewBooks).toHaveBeenCalledTimes(2);
    const cover = within(item).getByAltText('');
    fireEvent.error(cover);
    expect(cover).not.toBeInTheDocument();
    expect(item).toHaveTextContent(book.name);
    fireEvent.click(item);
    expect(await screen.findByText('已借完')).toBeInTheDocument();
});

test('离开首页时终止两组未完成的请求', () => {
    getPopularBooks.mockReturnValue(new Promise(() => {}));
    getNewBooks.mockReturnValue(new Promise(() => {}));
    const { unmount } = renderShelves();
    unmount();
    expect(getPopularBooks.mock.calls[0][0].aborted).toBe(true);
    expect(getNewBooks.mock.calls[0][0].aborted).toBe(true);
});
