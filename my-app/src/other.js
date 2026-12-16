import {
    Navigate, Link
} from "react-router-dom"
import React from 'react';
import { Button, Result } from 'antd';

function ProtectedRoute({ children }) {
    return localStorage.getItem('loggedUser') && localStorage.getItem('loggedToken')
        ? children : <Navigate to="/permissionerror" replace />;
}

const PageNotFound = ()=>{
    return(
        <Result
            status="404"
            title="404 页面不存在"
            subTitle="很抱歉，当前页面不存在"
            extra={<Link to="/">
                <Button type="primary">
                    前往主页
                </Button>
            </Link>}
        />
    )
}

export { ProtectedRoute, PageNotFound }
