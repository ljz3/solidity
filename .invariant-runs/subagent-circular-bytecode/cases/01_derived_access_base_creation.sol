contract Base {
    function marker() public pure returns (uint) { return 1; }
}

contract Derived is Base {
    function code() public pure returns (bytes memory) {
        return type(Base).creationCode;
    }
}
