contract A {
    function b() public pure returns (bytes memory) {
        return type(B).creationCode;
    }
}

contract B {
    function a() public pure returns (bytes memory) {
        return type(A).creationCode;
    }
}
