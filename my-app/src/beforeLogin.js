import { Button, Layout, Menu, theme, Dropdown, Typography, Space, Modal } from 'antd';
import { Link, useNavigate, Outlet, useSearchParams } from 'react-router-dom';
import { BookOutlined, ExclamationCircleFilled } from '@ant-design/icons';
import React from 'react';
import { BookList, Detail } from './bookdata';

const { Header, Content, Sider, Footer } = Layout;
const { Title } = Typography;

function getItem(label, key, icon, children, type) {
    return {
        key,
        icon,
        children,
        label,
        type,
    };
}
const items = [
    getItem('图书管理', 'sub1', <BookOutlined />, [getItem(<Link to="/preview/books">图书列表</Link>, 'g1'), getItem(<Link to="/preview/hotRanking">热门排行</Link>, 'g2')]),
]

const FrameForAll = ()=>{

    const {
        token: { colorBgContainer },
    } = theme.useToken();

    return (
        <>
            <Layout className="mainpage">
                <Header className="header">
                    <Title level={3} type="success" className="wetitle">图书管理系统</Title>
                    <LoginRegisterButton />
                </Header>
                <Layout>
                    <Sider
                    breakpoint="md"
                    collapsedWidth={0}
                        width={200}
                        style={{
                            background: colorBgContainer,
                        }}
                    >
                        <Menu
                            mode="inline"
                            defaultSelectedKeys={['1']}
                            defaultOpenKeys={['sub1']}
                            style={{
                                height: '100%',
                                borderRight: 0,
                            }}
                            items={items}
                        />
                    </Sider>
                    <Layout
                        style={{
                            padding: '0 24px 24px',
                        }}
                    >
                        <Content
                            style={{
                                padding: 24,
                                margin: 0,
                                minHeight: 280,
                                background: colorBgContainer,
                                overflow: 'auto',
                            }}
                        >
                            <Outlet />
                        </Content>
                        <Footer
                            style={{
                                textAlign: 'center',
                            }}
                        >
                            Book management system ©2023 Created by ZJC
                        </Footer>
                    </Layout>
                </Layout>
            </Layout>
        </>
    )
}

function previewActions(book) {
    return [
        <FakeBorrowCollect key="borrow" name="借阅" />,
        <Detail key="detail" data={book} />,
        <FakeBorrowCollect key="collect" name="收藏" />,
    ];
}

function BookPreview() {
    const [params] = useSearchParams();
    const keyword = (params.get('q') || '').trim();
    const requested = params.get('mode');
    const mode = ['semantic', 'hybrid'].includes(requested) ? requested : 'keyword';
    return (
        <BookList
            key={params.toString()}
            initialSearch={{ keyword, mode }}
            previewActions={previewActions}
        />
    );
}

const LoginRegisterButton = () => {

    const items = [
        {
            label: <Link to="/login">登录</Link>,
            key: '0',
        },
        {
            type: 'divider',
        },
        {
            label: <Link to="/register">注册</Link>,
            key: '1',
        },
        {
            type: 'divider',
        },
        {
            label: <Link to="/">首页</Link>,
            key: '2',
        },
    ];
    return (
        <Space wrap className="loginstatus">
            <Dropdown.Button
                menu={{
                    items,
                }}
                trigger={['click']}
            >
                登录/注册
            </Dropdown.Button>
        </Space>
    );
}

const { confirm } = Modal;

const FakeBorrowCollect = (props) => {
    const name = props.name

    const buttontype = name == "收藏" ? 'dashed' :'default'

    const navigate = useNavigate();

    const handleCilck = () => {
        confirm({
            title: '提示',
            icon: <ExclamationCircleFilled />,
            content: '收藏或借阅前请先登录！',
            okText: '去登录',
            cancelText: '取消',
            onOk() {
                navigate('/login')
            },
            onCancel() {
                
            },
        });
    }

    return (
        <>
            <Space>
                <Button onClick={handleCilck} type={buttontype}>{name}</Button>
            </Space>
        </>
    )
}



export { BookPreview, FrameForAll, FakeBorrowCollect };
