.text
.balign 16
.globl strspn_
strspn_:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t2, 0
.L1:
	lb t1, 0(a0)
	xor t0, t1, 0
	snez t0, t0
	beqz t0, .L10
	mv t0, a1
.L3:
	lb t3, 0(a1)
	xor t4, t3, 0
	snez t4, t4
	beqz t4, .L6
	xor t4, t3, t1
	snez t4, t4
	beqz t4, .L6
	add a1, a1, 1
	j .L3
.L6:
	xor t1, t3, 0
	snez t1, t1
	beqz t1, .L9
	addw t2, t2, 1
	add a0, a0, 1
	mv a1, t0
	j .L1
.L9:
	mv a0, t2
	j .L11
.L10:
	mv a0, t2
.L11:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type strspn_, @function
.size strspn_, .-strspn_
/* end function strspn_ */

.section .note.GNU-stack,"",@progbits
